# Claude Code Memory

## Project Overview

LLM proxy service that translates between OpenAI's Responses API and Chat Completions formats.

## Testing Workflow

- Use `docker` to build images
- Use `docker-compose` to start components
- Environment configured to run docker without sudo

## Python Environment

- Use the repo-local virtualenv: `source .venv/bin/activate` before running the project or tests

## Development Reminder

- When adding/modifying features: run scenario tests and update/add scenarios as needed
- Keep scenarios minimal and focused (smallest request + assertions that prove the behavior)

## Dependency Documentation

All external API dependencies are documented in `docs/dependencies/`:
- See `docs/dependencies/README.md` for structure and guidelines
- Each API gets its own markdown file with endpoints, schemas, and examples
- Include source URL, download date, and implementation notes
- Update quarterly or when APIs change

## Important Notes

**DO NOT write summary documents** for completed tasks. The work itself is the documentation.
