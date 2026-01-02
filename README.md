# Appian AI Doc Chat Backend

Production-quality backend service that provides REST APIs for Appian to ingest Google Drive/Docs documents and chat with them using RAG (Retrieval-Augmented Generation).

## Features

- **Document Ingestion**: Ingest documents from public Google Drive/Docs URLs
- **OCR Processing**: Extract text from PDFs and images using Google Cloud Document AI
- **Vector Search**: Store and retrieve document chunks using ChromaDB
- **RAG Chat**: Answer questions using OpenAI ChatGPT with source citations
- **Multi-language Support**: Handles English and Arabic content
- **Production Ready**: Structured logging, error handling, authentication, health checks

## Tech Stack

- **Python 3.11+**
- **FastAPI + Uvicorn** - Modern async web framework
- **SQLite** - Metadata and chat session storage
- **ChromaDB** - Vector database for embeddings
- **Google Cloud Document AI** - OCR for PDFs and images
- **OpenAI API** - Embeddings and chat completions

## Architecture

```
┌─────────────┐
│   Appian    │
└──────┬──────┘
       │ HTTP/REST
       ▼
┌─────────────────────────────────┐
│  FastAPI Backend (this project) │
│  ┌───────────────────────────┐  │
│  │  /v1/ingest               │  │
│  │  - Download from Drive    │  │
│  │  - OCR with Document AI   │  │
│  │  - Chunk & Embed (OpenAI) │  │
│  │  - Store in ChromaDB      │  │
│  └───────────────────────────┘  │
│  ┌───────────────────────────┐  │
│  │  /v1/chat                 │  │
│  │  - Embed query (OpenAI)   │  │
│  │  - Search ChromaDB        │  │
│  │  - Generate answer (GPT)  │  │
│  └───────────────────────────┘  │
└─────────────────────────────────┘
       │          │
       ▼          ▼
  ┌────────┐  ┌──────────┐
  │ SQLite │  │ ChromaDB │
  └────────┘  └──────────┘
```

## Prerequisites

### 1. Python 3.11+

On macOS:
```bash
brew install python@3.11
```

### 2. Google Cloud Setup

1. Create a Google Cloud project
2. Enable Document AI API
3. Create a Document AI Processor (OCR type)
4. Create a service account and download JSON key:
   - Go to IAM & Admin > Service Accounts
   - Create service account with "Document AI API User" role
   - Create and download JSON key
5. Note these values:
   - Project ID
   - Processor ID (from Document AI console)
   - Processor location (e.g., "us", "eu")

### 3. OpenAI API Key

Get your API key from https://platform.openai.com/api-keys

## Local Setup (macOS)

### 1. Clone and Setup

```bash
cd appianChat
```

### 2. Configure Environment

```bash
# Copy example env file
cp .env.example .env

# Edit .env with your actual values
nano .env  # or use your preferred editor
```

Required environment variables:
```bash
# API Security
APP_API_KEY=your-secure-api-key-here

# OpenAI
OPENAI_API_KEY=sk-your-openai-api-key-here

# Google Cloud Document AI
GCP_PROJECT_ID=your-gcp-project-id
DOCUMENT_AI_LOCATION=us
DOCUMENT_AI_PROCESSOR_ID=your-processor-id
GOOGLE_APPLICATION_CREDENTIALS=./path/to/service-account.json
```

### 3. Place Service Account JSON

```bash
# Place your Google Cloud service account JSON file in the project
# Update GOOGLE_APPLICATION_CREDENTIALS in .env to point to it
# Example: GOOGLE_APPLICATION_CREDENTIALS=./gcp-service-account.json
```

### 4. Run the Server

The `run.sh` script automatically creates a virtual environment if it doesn't exist.

```bash
# Development mode (foreground with auto-reload)
./run.sh dev

# Or production mode (background)
./run.sh start
./run.sh logs    # View logs
./run.sh status  # Check status
./run.sh stop    # Stop server
```

Manual setup:
```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run server
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 5. Verify Installation

```bash
# Health check
curl http://localhost:8000/health

# Readiness check
curl http://localhost:8000/ready

# API documentation
open http://localhost:8000/docs
```

## API Endpoints

### Health Check

```bash
GET /health
```

Response:
```json
{"ok": true}
```

### Readiness Check

```bash
GET /ready
```

Response:
```json
{
  "ok": true,
  "database": "connected",
  "vector_store": "connected"
}
```

### Document Ingestion

```bash
POST /v1/ingest
Headers:
  X-API-Key: your-api-key
Body:
{
  "kb_id": "kb1",
  "drive_url": "https://drive.google.com/file/d/FILE_ID/view",
  "title": "Optional Document Title",
  "language": "en"
}
```

Supported Drive URL formats:
- `https://drive.google.com/file/d/FILE_ID/view`
- `https://drive.google.com/open?id=FILE_ID`
- `https://docs.google.com/document/d/DOC_ID/edit`

Response:
```json
{
  "kb_id": "kb1",
  "doc_id": 1,
  "title": "Document Title",
  "status": "INDEXED",
  "chunks_indexed": 15
}
```

### Chat with RAG

```bash
POST /v1/chat
Headers:
  X-API-Key: your-api-key
Body:
{
  "kb_id": "kb1",
  "session_id": "optional-session-id",
  "message": "What is this document about?",
  "top_k": 5
}
```

Response:
```json
{
  "session_id": "uuid-session-id",
  "answer": "Based on the provided sources...",
  "sources": [
    {
      "doc_id": 1,
      "title": "Document Title",
      "page": 1,
      "chunk_index": 0,
      "snippet": "First 200 chars of chunk...",
      "drive_url": "https://drive.google.com/..."
    }
  ]
}
```

## Testing with cURL

### 1. Ingest a Document

```bash
# Make sure your Google Drive/Docs file is set to "Anyone with the link can view"

curl -X POST http://localhost:8000/v1/ingest \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-secure-api-key-here" \
  -d '{
    "kb_id": "demo_kb",
    "drive_url": "https://docs.google.com/document/d/YOUR_DOC_ID/edit",
    "title": "My Test Document",
    "language": "en"
  }'
```

### 2. Chat with the Document

```bash
curl -X POST http://localhost:8000/v1/chat \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-secure-api-key-here" \
  -d '{
    "kb_id": "demo_kb",
    "message": "What are the main topics covered?",
    "top_k": 5
  }'
```

### 3. Continue Conversation

```bash
# Use session_id from previous response
curl -X POST http://localhost:8000/v1/chat \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-secure-api-key-here" \
  -d '{
    "kb_id": "demo_kb",
    "session_id": "uuid-from-previous-response",
    "message": "Can you provide more details?",
    "top_k": 5
  }'
```

## Docker Deployment

### Build Image

```bash
docker build -t appian-ai-doc-chat .
```

### Run Container

```bash
docker run -d \
  --name appian-doc-chat \
  -p 8000:8000 \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/gcp-service-account.json:/app/gcp-service-account.json \
  -e APP_API_KEY=your-secure-api-key \
  -e OPENAI_API_KEY=sk-your-openai-key \
  -e GCP_PROJECT_ID=your-project-id \
  -e DOCUMENT_AI_LOCATION=us \
  -e DOCUMENT_AI_PROCESSOR_ID=your-processor-id \
  -e GOOGLE_APPLICATION_CREDENTIALS=/app/gcp-service-account.json \
  appian-ai-doc-chat
```

### Using Docker Compose

Create `docker-compose.yml`:

```yaml
version: '3.8'

services:
  appian-doc-chat:
    build: .
    ports:
      - "8000:8000"
    volumes:
      - ./data:/app/data
      - ./gcp-service-account.json:/app/gcp-service-account.json
    env_file:
      - .env
    restart: unless-stopped
```

Run:
```bash
docker-compose up -d
```

## Project Structure

```
appianChat/
├── app/
│   ├── __init__.py
│   ├── main.py                    # FastAPI application entry point
│   ├── api/
│   │   ├── __init__.py
│   │   └── routes.py              # API endpoints
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py              # Configuration management
│   │   └── security.py            # Authentication
│   ├── db/
│   │   ├── __init__.py
│   │   └── sqlite.py              # Database management
│   ├── models/
│   │   ├── __init__.py
│   │   └── schemas.py             # Pydantic models
│   └── services/
│       ├── __init__.py
│       ├── public_drive_downloader.py  # Google Drive downloader
│       ├── document_ai.py              # Document AI OCR
│       ├── chunking.py                 # Text chunking
│       ├── embeddings.py               # OpenAI embeddings
│       ├── vector_store.py             # ChromaDB integration
│       └── rag.py                      # RAG service
├── data/                          # Runtime data (SQLite, ChromaDB)
├── requirements.txt               # Python dependencies
├── Dockerfile                     # Docker image definition
├── .env.example                   # Environment variables template
├── .gitignore                     # Git ignore rules
├── run.sh                         # Local run script
└── README.md                      # This file
```

## Configuration

All configuration is managed through environment variables (see `.env.example`):

| Variable | Description | Default |
|----------|-------------|---------|
| `APP_API_KEY` | API key for authentication | Required |
| `OPENAI_API_KEY` | OpenAI API key | Required |
| `OPENAI_MODEL` | Chat model | `gpt-4o-mini` |
| `OPENAI_EMBED_MODEL` | Embedding model | `text-embedding-3-small` |
| `GCP_PROJECT_ID` | Google Cloud project ID | Required |
| `DOCUMENT_AI_LOCATION` | Processor location | Required |
| `DOCUMENT_AI_PROCESSOR_ID` | Processor ID | Required |
| `GOOGLE_APPLICATION_CREDENTIALS` | Path to service account JSON | Required |
| `APP_DB_PATH` | SQLite database path | `./data/app.db` |
| `APP_CHROMA_PATH` | ChromaDB storage path | `./data/chroma` |
| `CHUNK_MIN_SIZE` | Minimum chunk size | `800` |
| `CHUNK_MAX_SIZE` | Maximum chunk size | `1200` |
| `CHUNK_OVERLAP` | Chunk overlap | `150` |

## Error Handling

The API returns standard HTTP status codes:

- `200` - Success
- `400` - Bad Request (invalid URL, missing parameters)
- `401` - Unauthorized (invalid or missing API key)
- `500` - Internal Server Error
- `502` - Bad Gateway (upstream service failure - Drive, OpenAI, Document AI)

Error response format:
```json
{
  "detail": "Error message description",
  "request_id": "uuid"
}
```

## Troubleshooting

### Google Drive Download Fails

- Ensure file sharing is set to "Anyone with the link can view"
- For large files (>100MB), Drive may require manual download confirmation
- Check file ID is correct in the URL

### Document AI Errors

- Verify service account has "Document AI API User" role
- Check processor ID and location are correct
- Ensure `GOOGLE_APPLICATION_CREDENTIALS` points to valid JSON file

### OpenAI Errors

- Verify API key is valid and has credits
- Check rate limits if processing many documents
- Ensure model names are correct

### Database/ChromaDB Errors

- Ensure `./data/` directory exists and is writable
- Check disk space availability
- Verify no file permission issues

## Development

### Running Tests

```bash
# Activate virtual environment
source venv/bin/activate

# Run tests (when available)
pytest
```

### Code Quality

```bash
# Format code
black app/

# Lint
flake8 app/

# Type checking
mypy app/
```

## Production Deployment

For production deployment:

1. Use a production-grade WSGI server (already using Uvicorn)
2. Set up HTTPS/TLS termination (nginx, Cloudflare, etc.)
3. Configure proper CORS origins in `APP_CORS_ORIGINS`
4. Use strong `APP_API_KEY`
5. Monitor logs and set up alerts
6. Regular backups of `./data/` directory
7. Consider using managed PostgreSQL instead of SQLite for high concurrency
8. Use cloud storage for ChromaDB in multi-instance deployments

## License

MIT License - See LICENSE file for details

## Support

For issues, questions, or contributions, please create an issue in the repository.
