# AI Diff Review Service

A FastAPI-based asynchronous code review service that accepts unified Git diffs and produces structured security, correctness, performance, and style findings.

The service implements the Xsolla take-home task contract, including:

- Mock provider with deterministic findings
- Local LLM provider using Ollama
- Asynchronous review jobs
- Unified diff parsing
- File-boundary-aware chunking
- Result caching
- Idempotency keys
- Server-Sent Events (SSE)
- Persistent event replay
- Bearer authentication
- Rate limiting
- Concurrent job processing
- Structured error responses
- Payload size enforcement

## Architecture

```text
Client
  |
  | HTTP + Bearer Token
  v
FastAPI
  |
  +-------------------+
  |                   |
  v                   v
Review API        SQLite Database
  |                   |
  |                   +-- Jobs
  |                   +-- Findings
  |                   +-- Events
  |                   +-- Idempotency
  |
  v
Background Worker
  |
  +-------------------+
  |                   |
  v                   v
Mock Provider      LLM Provider
                      |
                      v
                   Ollama
                      |
                      v
                 llama3.2:3b