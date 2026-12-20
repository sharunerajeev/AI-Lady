# Knowledge Base Management

This directory stores JSON knowledge files loaded by `VectorStoreService` (`app/services/vector_service.py`) alongside the baseline entries in `data/insurance_faq.py`.

## Structure

```text
knowledge_base/
├── README.md
├── company_info.json
├── products/
│   ├── auto_insurance.json
│   ├── health_insurance.json
│   ├── home_insurance.json
│   └── life_insurance.json
└── policies/
    └── claims_process.json
```

## File Format

```json
{
  "category": "life_insurance",
  "company_name": "Your Company Name",
  "items": [
    {
      "question": "What life insurance products do you offer?",
      "answer": "Specific policy details, coverage limits, and terms...",
      "keywords": ["life insurance", "term life", "products"],
      "priority": "high"
    }
  ]
}
```

### Fields
- `question` — Question text used for keyword matching and displayed as context to the LLM.
- `answer` — Detailed, factual answer.
- `keywords` — Single words or multi-word phrases that boost match relevance.
- `priority` — `"high"`, `"medium"`, or `"low"` (adds a relevance boost only when the item matches at least one term in the query).

## Reloading Changes

After editing or adding JSON files, restart the app or trigger a live reload:

```bash
curl -X POST http://localhost:8000/api/v1/admin/knowledge/reload
```

Check loaded item counts by category and priority:

```bash
curl http://localhost:8000/api/v1/admin/knowledge/stats
```

## Security Notes
- Do not store customer PII or credentials in knowledge base JSON files.
- Keep placeholder/demo company contact details updated before deploying for a real organization.
