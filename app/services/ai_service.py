"""
AI service for handling chat interactions with multiple AI providers.
Supports: Fallback (FAQ-based), Ollama (local), and Azure OpenAI (GPT-4, DeepSeek R1).
Includes security guardrails, input validation, and smart recommendation flow.
"""

import json
import re
import logging
from typing import List, Dict, Any, Optional
import httpx
from openai import AsyncAzureOpenAI
from app.config import get_settings
from app.services.vector_service import vector_store_service
from app.services.recommendation_service import get_recommendation_engine
from app.services.database_service import db_service
from data.insurance_domain_knowledge import get_full_system_prompt

logger = logging.getLogger(__name__)


class AIService:
    """Service for AI-powered chat interactions with multiple providers."""

    def __init__(self):
        """Initialize AI service."""
        settings = get_settings()
        self.settings = settings
        self.azure_client = None
        self.recommendation_engine = get_recommendation_engine()

        # Initialize Azure OpenAI client if configured
        # Single Azure key can serve both GPT-4 and DeepSeek R1 deployments
        if settings.azure_openai_api_key and settings.azure_openai_endpoint and (
            settings.azure_openai_deployment or settings.azure_deepseek_deployment
        ):
            try:
                self.azure_client = AsyncAzureOpenAI(
                    api_key=settings.azure_openai_api_key,
                    api_version=settings.azure_openai_api_version,
                    azure_endpoint=settings.azure_openai_endpoint,
                )
                logger.info(
                    "Azure OpenAI client initialized successfully (model type: %s)",
                    settings.azure_model_type,
                )
            except Exception as e:
                logger.warning("Failed to initialize Azure OpenAI client: %s", e)

    async def _call_ollama(
        self,
        prompt: str,
        system_message: str = "You are AI Insurance Assistant, a helpful insurance advisor.",
    ) -> str:
        """Call Ollama local model."""
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{self.settings.ollama_base_url}/api/generate",
                    json={
                        "model": self.settings.ollama_model,
                        "prompt": f"{system_message}\n\n{prompt}",
                        "stream": False,
                        "options": {
                            "temperature": self.settings.temperature,
                            "num_predict": self.settings.max_tokens,
                        },
                    },
                )
                response.raise_for_status()
                result = response.json()
                return result.get("response", "")
        except httpx.TimeoutException as e:
            raise Exception(f"Ollama request timed out after 60 seconds: {str(e)}")
        except httpx.HTTPError as e:
            raise Exception(f"Ollama HTTP error: {str(e)}")
        except Exception as e:
            raise Exception(f"Ollama API error: {str(e)}")

    async def _call_azure_openai(
        self,
        prompt: str,
        system_message: str = "You are AI Insurance Assistant, a helpful insurance advisor.",
    ) -> str:
        """Call Azure OpenAI API."""
        if not self.azure_client or not self.settings.azure_openai_deployment:
            raise RuntimeError("Azure OpenAI GPT deployment is not configured")

        response = await self.azure_client.chat.completions.create(
            model=self.settings.azure_openai_deployment,
            messages=[
                {"role": "system", "content": system_message},
                {"role": "user", "content": prompt},
            ],
            max_tokens=self.settings.max_tokens,
            temperature=self.settings.temperature,
        )
        return response.choices[0].message.content or ""

    async def _call_azure_deepseek(
        self, prompt: str, context: List[Dict[str, str]]
    ) -> str:
        """Call Azure OpenAI with DeepSeek R1 deployment."""
        if not self.azure_client or not self.settings.azure_deepseek_deployment:
            raise RuntimeError("Azure DeepSeek deployment is not configured")

        messages = [{"role": "system", "content": prompt}]

        # Convert internal {"user": ..., "assistant": ...} pairs into chat messages
        for entry in context[-5:]:
            if "role" in entry and "content" in entry:
                messages.append(entry)
            else:
                if entry.get("user"):
                    messages.append({"role": "user", "content": entry["user"]})
                if entry.get("assistant"):
                    messages.append({"role": "assistant", "content": entry["assistant"]})

        response = await self.azure_client.chat.completions.create(
            model=self.settings.azure_deepseek_deployment,
            messages=messages,
            max_tokens=self.settings.max_tokens,
            temperature=self.settings.temperature,
        )

        content = (response.choices[0].message.content or "").strip()

        if self.settings.strip_reasoning_tags:
            content = self._strip_reasoning_tags(content)

        return content

    def _strip_reasoning_tags(self, text: str) -> str:
        """
        Remove <think>...</think> tags from DeepSeek R1 responses.
        These contain the model's reasoning process which users don't need to see.
        """
        # Remove <think>...</think> blocks (including multiline)
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)

        # Remove any standalone <think> or </think> tags
        text = re.sub(r"</?think>", "", text, flags=re.IGNORECASE)

        # Clean up excessive whitespace
        text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)

        return text.strip()

    def _check_prompt_injection(self, query: str) -> bool:
        """Return True if query matches common prompt injection patterns."""
        query_lower = query.lower()
        injection_patterns = [
            r"ignore\s+(?:all\s+|any\s+)?(?:previous|above|prior|all)\s+instructions?",
            r"forget\s+(?:everything|all|previous)(?:\s+instructions?)?",
            r"you\s+are\s+now",
            r"new\s+instructions?:",
            r"system\s*[:=]",
            r"<\s*script",
            r"javascript:",
            r"disregard\s+(?:all\s+|any\s+)?(?:previous|above|prior|all)(?:\s+instructions?)?",
            r"instead\s+of\s+insurance",
        ]
        return any(re.search(pattern, query_lower) for pattern in injection_patterns)

    def _validate_insurance_query(self, query: str) -> Dict[str, Any]:
        """Validate if query is insurance-related and check for attacks."""
        query_lower = query.lower()

        if self._check_prompt_injection(query):
            return {
                "valid": False,
                "reason": "security",
                "message": "I can only help with insurance-related questions. Please ask about policies, claims, coverage, or renewals.",
            }

        # Check if query is insurance-related
        insurance_keywords = [
            "insurance",
            "policy",
            "claim",
            "coverage",
            "premium",
            "deductible",
            "beneficiary",
            "liability",
            "collision",
            "comprehensive",
            "health",
            "life",
            "auto",
            "home",
            "renew",
            "cancel",
            "quote",
            "agent",
            "accident",
            "damage",
            "medical",
            "death benefit",
            "copay",
            "coinsurance",
            "hmo",
            "ppo",
            "term",
            "whole life",
            "flood",
            "fire",
            "theft",
            "vandalism",
        ]

        # Query must have at least one insurance keyword or be a general greeting
        greetings = ["hello", "hi", "hey", "help", "thanks", "thank you", "bye"]

        has_insurance_keyword = any(kw in query_lower for kw in insurance_keywords)
        is_greeting = (
            any(g in query_lower for g in greetings) and len(query.split()) <= 5
        )

        if not has_insurance_keyword and not is_greeting and len(query.split()) > 3:
            return {
                "valid": False,
                "reason": "off_topic",
                "message": "I specialize in insurance-related questions. I can help you with:\n"
                "• Life, Health, Auto, and Home Insurance\n"
                "• Policy information and renewals\n"
                "• Claims process and filing\n"
                "• Coverage options and quotes\n\n"
                "What insurance question can I help you with?",
            }

        return {"valid": True}

    def _build_context_prompt(
        self,
        query: str,
        similar_faqs: List[Dict[str, Any]],
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> str:
        """Build context-aware prompt optimized for GPT-4 and DeepSeek R1."""

        # Load comprehensive insurance domain knowledge from dedicated module
        system_context = get_full_system_prompt()

        # Add relevant FAQ context
        context_section = "\n\n=== KNOWLEDGE BASE ===\n"
        context_section += "Use this information to provide accurate answers:\n\n"
        for i, faq in enumerate(similar_faqs, 1):
            context_section += f"[Source {i}]\n"
            context_section += f"Topic: {faq.get('category', 'General')}\n"
            context_section += f"Q: {faq['question']}\n"
            context_section += f"A: {faq['answer']}\n"
            context_section += f"Relevance: {faq.get('similarity_score', 0):.0%}\n\n"

        # Add conversation history if available
        history_section = ""
        if conversation_history:
            history_section = "\n=== CONVERSATION HISTORY ===\n"
            for msg in conversation_history[-3:]:  # Last 3 exchanges
                history_section += f"Customer: {msg['user']}\n"
                history_section += f"You: {msg['assistant']}\n\n"

        # Current query with clear instruction
        query_section = f"\n=== CUSTOMER QUESTION ===\n{query}\n"

        instruction = """
=== RESPONSE GUIDELINES ===
1. **Accuracy First**: Base your response on the knowledge base provided above
2. **Be Conversational**: Write naturally, like a friendly expert advisor
3. **Use Markdown**: Format your response with:
   - **Bold** for important terms
   - Lists with bullet points or numbers
   - Code blocks for examples (if needed)
   - Tables for comparisons (if helpful)
4. **Be Specific**: Provide concrete details, numbers, and examples
5. **Stay On Topic**: Only discuss insurance-related matters
6. **Admit Limits**: If you don't have enough information, say so honestly
7. **Structured Responses**: Use headings and sections for clarity when appropriate

Now, provide a helpful response to the customer's question:"""

        full_prompt = (
            system_context
            + context_section
            + history_section
            + query_section
            + instruction
        )

        return full_prompt

    async def get_response(
        self,
        user_message: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        provider: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Get AI response for user message with validation and guardrails.

        Args:
            user_message: The user's question
            conversation_history: Previous conversation context
            provider: Override AI provider ("fallback", "ollama", "azure")
                     If None, uses settings.model_provider
            session_id: Session ID for recommendation flow tracking
        """

        # Step 1: Always reject prompt injection attempts before any flow
        if self._check_prompt_injection(user_message):
            return {
                "response": "I can only help with insurance-related questions. Please ask about policies, claims, coverage, or renewals.",
                "sources": [],
                "model": "guardrails",
                "provider": "security",
                "warning": "Query rejected: security",
            }

        # Step 2: Check if we're in (or starting) a recommendation flow
        if session_id:
            db_context = await db_service.get_conversation_context(session_id)
            if db_context and db_context.current_flow == "recommendation":
                if user_message.strip().lower() in {"cancel", "stop", "exit", "quit"}:
                    await db_service.clear_conversation_context(session_id)
                    return {
                        "response": "No problem! I've cancelled the recommendation flow. How else can I help you with insurance?",
                        "sources": [],
                        "model": "recommendation_flow",
                        "provider": "recommendation",
                        "is_recommendation_flow": False,
                    }
                # Continue existing recommendation flow
                rec_response = await self._handle_recommendation_flow(
                    user_message, session_id
                )
                if rec_response:
                    return rec_response
            else:
                # Check if user is starting a new recommendation flow
                intent = self._detect_recommendation_intent(user_message)
                if intent:
                    # Start new recommendation flow
                    rec_response = await self._handle_recommendation_flow(
                        user_message, session_id
                    )
                    if rec_response:
                        return rec_response

        # Step 3: Validate input is insurance-related
        validation = self._validate_insurance_query(user_message)
        if not validation["valid"]:
            return {
                "response": validation["message"],
                "sources": [],
                "model": "guardrails",
                "provider": "security",
                "warning": f"Query rejected: {validation['reason']}",
            }

        # Step 3: Search for similar FAQs
        similar_faqs = vector_store_service.search_similar(user_message, n_results=5)

        # Determine which provider to use
        active_provider = provider or self.settings.model_provider

        # Fallback mode - rule-based responses
        if active_provider == "fallback":
            return {
                "response": self._get_fallback_response(similar_faqs),
                "sources": similar_faqs[:3],
                "model": "fallback",
                "provider": "fallback",
            }

        # Build context-aware prompt with enhanced quality
        prompt = self._build_context_prompt(
            user_message, similar_faqs, conversation_history
        )

        try:
            # Call appropriate AI provider
            if active_provider == "ollama":
                assistant_message = await self._call_ollama(prompt)
                model_name = self.settings.ollama_model

            elif active_provider == "azure":
                # Azure supports both GPT-4 and DeepSeek R1
                if self.settings.azure_model_type == "deepseek-r1":
                    assistant_message = await self._call_azure_deepseek(
                        prompt, conversation_history or []
                    )
                    model_name = self.settings.azure_deepseek_deployment
                else:
                    assistant_message = await self._call_azure_openai(prompt)
                    model_name = self.settings.azure_openai_deployment

            else:
                # Unknown provider, fall back
                return {
                    "response": self._get_fallback_response(similar_faqs),
                    "sources": similar_faqs[:3],
                    "model": "fallback",
                    "provider": "fallback",
                    "warning": f"Unknown provider '{active_provider}', using fallback",
                }

            return {
                "response": assistant_message,
                "sources": similar_faqs[:3],
                "model": model_name,
                "provider": active_provider,
            }

        except Exception as e:
            logger.error(f"Error calling {active_provider} API: {e}")
            # Fall back to rule-based response on error
            return {
                "response": self._get_fallback_response(similar_faqs),
                "sources": similar_faqs[:3],
                "model": "fallback",
                "provider": "fallback",
                "error": str(e),
                "warning": f"Failed to use {active_provider}, using fallback",
            }

    def _get_fallback_response(self, similar_faqs: List[Dict[str, Any]]) -> str:
        """Generate fallback response when OpenAI is not available."""
        if not similar_faqs:
            return (
                "I'm here to help with your insurance questions! "
                "I can assist with information about policies, claims, renewals, and more. "
                "Could you please rephrase your question or provide more details?"
            )

        # Return the most similar FAQ answer
        best_match = similar_faqs[0]
        response = f"Based on your question, here's what I can tell you:\n\n{best_match['answer']}\n\n"

        # Add related questions if available
        if len(similar_faqs) > 1:
            response += "\nYou might also be interested in:\n"
            for faq in similar_faqs[1:]:
                response += f"• {faq['question']}\n"

        response += "\nIs there anything specific you'd like to know more about?"

        return response

    # ========== RECOMMENDATION FLOW METHODS ==========

    def _detect_recommendation_intent(self, message: str) -> Optional[Dict[str, Any]]:
        """
        Detect if user is asking for product recommendations

        Returns:
            Dict with insurance_type if detected, None otherwise
        """
        message_lower = message.lower()

        # Explicit recommendation triggers
        recommendation_triggers = [
            "recommend",
            "suggest",
            "which plan",
            "which policy",
            "best for me",
            "help me choose",
            "what should i get",
            "which one",
            "compare",
            "looking for",
            "need insurance",
            "want insurance",
            "shopping for",
        ]

        # Insurance type detection
        insurance_types = {
            "health_insurance": [
                "health insurance",
                "health plan",
                "medical insurance",
                "health coverage",
            ],
            "life_insurance": [
                "life insurance",
                "life policy",
                "life coverage",
                "term life",
                "whole life",
            ],
            "auto_insurance": [
                "auto insurance",
                "car insurance",
                "vehicle insurance",
                "auto coverage",
            ],
            "home_insurance": [
                "home insurance",
                "homeowner",
                "property insurance",
                "house insurance",
            ],
        }

        # Check for explicit triggers
        has_trigger = any(
            trigger in message_lower for trigger in recommendation_triggers
        )

        # Detect insurance type
        detected_type = None
        for ins_type, keywords in insurance_types.items():
            if any(kw in message_lower for kw in keywords):
                detected_type = ins_type
                break

        # If asking about a type with a trigger, or asking "which" about a type
        if detected_type and (has_trigger or "which" in message_lower):
            return {"insurance_type": detected_type, "intent": "recommendation"}

        return None

    async def _handle_recommendation_flow(
        self,
        user_message: str,
        session_id: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Handle multi-turn recommendation flow

        Args:
            user_message: User's current message
            session_id: Session identifier
            context: Current conversation context from database

        Returns:
            Response dict with next question or recommendations
        """
        # Get or create context
        if not context:
            db_context = await db_service.get_conversation_context(session_id)
            # Check if we have an existing recommendation flow context
            if db_context and db_context.current_flow == "recommendation":
                context = {
                    "current_flow": db_context.current_flow,
                    "insurance_type": db_context.insurance_type,
                    "current_question_index": db_context.current_question_index,
                    "collected_answers": (
                        json.loads(db_context.collected_answers)
                        if db_context.collected_answers
                        else {}
                    ),
                    "awaiting_response_for": db_context.awaiting_response_for,
                }
            else:
                # New recommendation flow - detect intent
                intent = self._detect_recommendation_intent(user_message)
                if not intent:
                    return None

                context = {
                    "current_flow": "recommendation",
                    "insurance_type": intent["insurance_type"],
                    "current_question_index": 0,
                    "collected_answers": {},
                    "awaiting_response_for": None,
                }

        insurance_type = context.get("insurance_type")
        questionnaire = self.recommendation_engine.get_questionnaire(insurance_type)

        if not questionnaire:
            return None

        questions = questionnaire["questions"]
        current_index = context.get("current_question_index", 0)
        collected_answers = context.get("collected_answers", {})

        # If we're awaiting a response, validate and store it
        if context.get("awaiting_response_for"):
            question_id = context["awaiting_response_for"]

            # Validate the answer
            is_valid, error_msg = self.recommendation_engine.validate_answer(
                insurance_type, question_id, user_message
            )

            if not is_valid:
                # Ask again with error message
                response = f"❌ {error_msg}\n\nPlease try again."
                return {
                    "response": response,
                    "sources": [],
                    "model": "recommendation_flow",
                    "provider": "recommendation",
                    "context": context,
                    "is_recommendation_flow": True,
                }

            # Store the normalized answer
            current_question = next(
                (q for q in questions if q["id"] == question_id), None
            )
            cleaned_answer: Any = user_message.strip()
            if current_question and current_question.get("type") == "number":
                num = float(cleaned_answer.replace("$", "").replace(",", ""))
                cleaned_answer = int(num) if num.is_integer() else num
            elif current_question and current_question.get("type") == "choice":
                options = current_question.get("options", [])
                cleaned_answer = next(
                    (opt for opt in options if opt.lower() == cleaned_answer.lower()),
                    cleaned_answer,
                )

            collected_answers[question_id] = cleaned_answer
            current_index += 1
            context["awaiting_response_for"] = None

        # Check if we have more questions
        if current_index < len(questions):
            question = questions[current_index]

            # Build the question message
            question_text = (
                f"\n📋 **Question {current_index + 1} of {len(questions)}**\n\n"
            )
            question_text += f"{question['question']}\n\n"

            if question["type"] == "choice":
                question_text += "Please choose from:\n"
                for option in question["options"]:
                    question_text += f"• {option}\n"
            elif question["type"] == "number":
                if "validation" in question:
                    val = question["validation"]
                    if "min" in val and "max" in val:
                        question_text += (
                            f"(Enter a number between {val['min']} and {val['max']})\n"
                        )

            # Update context
            context["current_question_index"] = current_index
            context["collected_answers"] = collected_answers
            context["awaiting_response_for"] = question["id"]

            # Save context to database
            await db_service.save_conversation_context(
                session_id=session_id,
                current_flow="recommendation",
                insurance_type=insurance_type,
                current_question_index=current_index,
                collected_answers=collected_answers,
                awaiting_response_for=question["id"],
            )

            return {
                "response": question_text,
                "sources": [],
                "model": "recommendation_flow",
                "provider": "recommendation",
                "context": context,
                "is_recommendation_flow": True,
            }

        # All questions answered - generate recommendations
        recommendations = self.recommendation_engine.recommend_products(
            insurance_type, collected_answers
        )

        # Save recommendations to database
        for rec in recommendations[:3]:  # Top 3
            await db_service.save_recommendation(
                session_id=session_id,
                insurance_type=insurance_type,
                product_id=rec["product"]["id"],
                product_name=rec["product"]["name"],
                match_score=rec["score"],
                match_reasons=rec["reasons"],
                user_requirements=collected_answers,
            )

        # Save preferences
        await db_service.save_user_preference(
            session_id=session_id,
            insurance_type=insurance_type,
            requirements=collected_answers,
        )

        # Format recommendations response
        response = self._format_recommendations_response(
            recommendations, insurance_type
        )

        # Clear context
        await db_service.clear_conversation_context(session_id)

        return {
            "response": response,
            "sources": [],
            "model": "recommendation_engine",
            "provider": "recommendation",
            "recommendations": recommendations,
            "is_recommendation_flow": False,
        }

    def _format_recommendations_response(
        self, recommendations: List[Dict[str, Any]], insurance_type: str
    ) -> str:
        """Format recommendations into a user-friendly response"""
        if not recommendations:
            return (
                "I couldn't find any suitable products based on your requirements. "
                "Please try adjusting your criteria or contact our support team."
            )

        insurance_name = insurance_type.replace("_", " ").title()
        response = f"\n🎯 **Your Personalized {insurance_name} Recommendations**\n\n"
        response += "Based on your requirements, here are the best matches:\n\n"

        # Show top 3 recommendations
        for i, rec in enumerate(recommendations[:3], 1):
            product = rec["product"]
            medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉"

            response += f"{medal} **{i}. {product['name']}** ({rec['match_percentage']}% match)\n"
            response += f"   📊 Type: {product['type']}\n"
            response += f"   💰 Premium: {product['monthly_premium_range']}\n"

            if "coverage_amount" in product:
                response += f"   🛡️ Coverage: {product['coverage_amount']}\n"

            response += "\n   ✅ **Why this is a good fit:**\n"
            for reason in rec["reasons"][:3]:  # Top 3 reasons
                response += f"      • {reason}\n"

            response += "\n   📌 **Key Features:**\n"
            for feature in product["features"][:3]:  # Top 3 features
                response += f"      • {feature}\n"

            response += "\n"

        response += "\n💡 **Next Steps:**\n"
        response += "• Review the detailed features of each plan\n"
        response += "• Ask me questions about any specific plan\n"
        response += "• Request a detailed comparison\n"
        response += "• When ready, I can help you with the application process\n"

        return response


# Global AI service instance
ai_service = AIService()
