# Dependency System Documentation

This directory contains reference documentation for external APIs and systems that this LLM proxy service depends on or provides compatibility with.

## Purpose

- **API Reference**: Quick lookup for API specifications and parameters
- **Implementation Guide**: Details for implementing compatibility layers
- **Version Tracking**: Record of API versions and changes over time
- **Offline Access**: No internet needed to reference API details during development

## Documentation Guidelines

### Required Sections for Each API

1. **Header Metadata** - Source URL, download date, purpose
2. **Overview** - Brief description, key capabilities, links to guides
3. **API Endpoints** - All endpoints with parameters and examples
4. **Object Schemas** - Complete data structure definitions
5. **Implementation Notes** - Project-specific guidance for format conversion and state management
6. **Examples** - cURL and JSON examples for common use cases
7. **References** - Links to official docs and internal implementation files

### Best Practices

- Store all docs in git with the codebase
- Include timestamps on all updates
- Link to official documentation
- Include complete examples for offline use
- Add project-specific implementation notes
- Update quarterly or when APIs change

---

## Contents

### OpenAI APIs

#### [OpenAI Responses API](./openai-responses-api.md)
- **Source**: https://platform.openai.com/docs/api-reference/responses
- **Last Updated**: 2026-01-15
- **Implementation**: `app/services/responses_service.py`

**Key Features:**
- Stateful conversations with `previous_response_id`
- Built-in tools (web search, file search, computer use)
- Function calling for custom integrations
- Background processing and streaming support
- Conversation compaction for long-running chats

---

## Related Project Files

### Current Implementation

- `app/models/responses_api.py` - Pydantic models for Responses API
- `app/services/responses_service.py` - Service layer for Responses API
- `app/api/v1/responses.py` - API endpoints
- `app/models/converters.py` - Format conversion utilities
- `app/services/format_converter.py` - Response format converters

### Configuration

- `app/config.py` - Backend API type configuration
  - `BACKEND_OPENAI_API_TYPE` - Use "responses" to enable Responses API mode
  - `BACKEND_GEMINI_API_TYPE` - Backend type for Gemini provider

---

## Quick Reference

```bash
# Find endpoint details
cat openai-responses-api.md | grep "Create a model response" -A 20

# Check parameter usage
grep -r "previous_response_id" .

# Review implementation notes
grep -A 10 "Implementation Notes" *.md
```

---

_Last updated: 2026-01-15_
