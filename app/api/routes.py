"""
API routes for the AI Insurance Assistant.
"""

from datetime import datetime, timezone
import json
import uuid
import httpx
from fastapi import APIRouter, HTTPException, Query, status
from app.api.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationHistoryResponse,
    HealthResponse,
)
from app.services.ai_service import ai_service
from app.services.database_service import db_service
from app.services.vector_service import vector_store_service
from app.config import get_settings

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    settings = get_settings()

    # Check AI provider status
    provider_status = {
        "ollama": False,
        "azure": False,
    }

    # Determine active model
    active_model = None
    if settings.model_provider == "azure":
        active_model = (
            settings.azure_deepseek_deployment
            if settings.azure_model_type == "deepseek-r1"
            else settings.azure_openai_deployment
        ) or settings.azure_model_type
    elif settings.model_provider == "ollama":
        active_model = settings.ollama_model

    # Check Ollama
    if settings.model_provider == "ollama":
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{settings.ollama_base_url}/api/tags", timeout=2.0
                )
                provider_status["ollama"] = response.status_code == 200
        except Exception:
            pass

    # Check Azure OpenAI (requires key, endpoint, and active deployment)
    provider_status["azure"] = settings.azure_configured

    return HealthResponse(
        status="healthy",
        app_name=settings.app_name,
        version=settings.app_version,
        azure_configured=provider_status["azure"],
        model_provider=settings.model_provider,
        available_providers=provider_status,
        active_model=active_model,
    )


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Chat endpoint for user interactions.

    - **message**: User's message/question
    - **session_id**: Optional session ID for conversation continuity
    """
    try:
        # Generate session ID if not provided
        session_id = request.session_id or str(uuid.uuid4())

        # Get conversation history
        history = await db_service.get_conversation_history(session_id, limit=5)
        conversation_history = [
            {"user": conv.user_message, "assistant": conv.assistant_message}
            for conv in history
        ]

        # Get AI response
        ai_response = await ai_service.get_response(
            request.message,
            conversation_history,
            provider=request.provider,
            session_id=session_id,
        )

        # Save conversation with recommendation flow tracking
        is_rec_flow = ai_response.get("is_recommendation_flow", False)
        context_data = ai_response.get("context") if is_rec_flow else None

        await db_service.save_conversation(
            session_id=session_id,
            user_message=request.message,
            assistant_message=ai_response["response"],
            is_recommendation_flow=is_rec_flow,
            context_data=context_data,
        )

        return ChatResponse(
            response=ai_response["response"],
            session_id=session_id,
            sources=ai_response.get("sources", []),
            model=ai_response["model"],
            provider=ai_response.get("provider", "unknown"),
            timestamp=datetime.now(timezone.utc),
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing chat request: {str(e)}",
        )


@router.get("/conversations/{session_id}", response_model=ConversationHistoryResponse)
async def get_conversation_history(
    session_id: str, limit: int = Query(10, ge=1, le=100)
):
    """
    Get conversation history for a session.

    - **session_id**: Session ID to retrieve history for
    - **limit**: Maximum number of conversations to return
    """
    try:
        conversations = await db_service.get_conversation_history(session_id, limit)

        conversation_list = [
            {
                "id": conv.id,
                "user_message": conv.user_message,
                "assistant_message": conv.assistant_message,
                "timestamp": conv.timestamp.isoformat(),
                "rating": conv.rating,
            }
            for conv in conversations
        ]

        return ConversationHistoryResponse(
            session_id=session_id,
            conversations=conversation_list,
            count=len(conversation_list),
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving conversation history: {str(e)}",
        )


@router.post("/conversations/{conversation_id}/rate")
async def rate_conversation(conversation_id: int, rating: int):
    """
    Rate a conversation (1-5 stars).

    - **conversation_id**: ID of the conversation to rate
    - **rating**: Rating value (1-5)
    """
    if rating < 1 or rating > 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rating must be between 1 and 5",
        )

    try:
        conversation = await db_service.rate_conversation(conversation_id, rating)

        if not conversation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found"
            )

        return {"message": "Rating saved successfully", "rating": rating}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error saving rating: {str(e)}",
        )


@router.post("/admin/knowledge/reload")
async def reload_knowledge_base():
    """
    Reload the knowledge base from files (admin endpoint).

    Use this after updating knowledge base JSON files to refresh the in-memory data
    without restarting the server.
    """
    try:
        result = vector_store_service.reload_knowledge_base()
        return {
            "status": "success",
            "message": result["message"],
            "total_items": result["total_items"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error reloading knowledge base: {str(e)}",
        )


@router.get("/admin/knowledge/stats")
async def get_knowledge_stats():
    """
    Get statistics about the knowledge base (admin endpoint).

    Returns information about loaded FAQs, categories, and sources.
    """
    try:
        if not vector_store_service.faqs:
            vector_store_service.initialize_knowledge_base()
        faqs = vector_store_service.faqs

        # Count by category
        categories = {}
        priorities = {"high": 0, "medium": 0, "low": 0}

        for faq in faqs:
            cat = faq.get("category", "general")
            categories[cat] = categories.get(cat, 0) + 1

            priority = faq.get("priority", "medium")
            priorities[priority] = priorities.get(priority, 0) + 1

        return {
            "total_items": len(faqs),
            "categories": categories,
            "priorities": priorities,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error getting knowledge stats: {str(e)}",
        )


# ========== RECOMMENDATION ENDPOINTS ==========


@router.get("/recommendations/{session_id}")
async def get_recommendation_history(
    session_id: str, insurance_type: str = None, limit: int = 10
):
    """
    Get recommendation history for a session.

    - **session_id**: Session ID to retrieve recommendations for
    - **insurance_type**: Optional filter by insurance type
    - **limit**: Maximum number of recommendations to return
    """
    try:
        recommendations = await db_service.get_recommendation_history(
            session_id, insurance_type, limit
        )

        result = []
        for rec in recommendations:
            result.append(
                {
                    "id": rec.id,
                    "insurance_type": rec.insurance_type,
                    "product_id": rec.product_id,
                    "product_name": rec.product_name,
                    "match_score": rec.match_score,
                    "match_reasons": rec.match_reasons,
                    "user_requirements": rec.user_requirements,
                    "recommended_at": rec.recommended_at.isoformat(),
                    "user_feedback": rec.user_feedback,
                    "feedback_notes": rec.feedback_notes,
                }
            )

        return {
            "session_id": session_id,
            "recommendations": result,
            "count": len(result),
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving recommendations: {str(e)}",
        )


@router.post("/recommendations/{recommendation_id}/feedback")
async def update_recommendation_feedback(
    recommendation_id: int, feedback: str, notes: str = None
):
    """
    Update feedback for a recommendation.

    - **recommendation_id**: ID of the recommendation
    - **feedback**: Feedback type (accepted, rejected, pending)
    - **notes**: Optional feedback notes
    """
    if feedback not in ["accepted", "rejected", "pending"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Feedback must be 'accepted', 'rejected', or 'pending'",
        )

    try:
        recommendation = await db_service.update_recommendation_feedback(
            recommendation_id, feedback, notes
        )

        if not recommendation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Recommendation not found"
            )

        return {
            "message": "Feedback saved successfully",
            "recommendation_id": recommendation_id,
            "feedback": feedback,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error saving feedback: {str(e)}",
        )


@router.get("/preferences/{session_id}")
async def get_user_preferences(session_id: str, insurance_type: str = None):
    """
    Get saved user preferences.

    - **session_id**: Session ID
    - **insurance_type**: Optional filter by insurance type
    """
    try:
        preferences = await db_service.get_user_preferences(session_id, insurance_type)

        result = []
        for pref in preferences:
            result.append(
                {
                    "id": pref.id,
                    "insurance_type": pref.insurance_type,
                    "requirements": json.loads(pref.requirements),
                    "created_at": pref.created_at.isoformat(),
                    "updated_at": pref.updated_at.isoformat(),
                }
            )

        return {"session_id": session_id, "preferences": result, "count": len(result)}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving preferences: {str(e)}",
        )
