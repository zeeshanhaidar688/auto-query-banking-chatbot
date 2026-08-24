# Auto Query Banking Chatbot

An internal FastAPI chatbot that allows authorized bank employees to query loan, customer, product, stage, and status information using natural-language questions.

## Features

- Natural-language banking queries
- Loan and customer lookup
- Product search
- Loan-stage and status queries
- SQL Server integration
- FastAPI REST API
- Browser-based chatbot interface

## Setup

1. Clone the repository.
2. Create and activate a Python virtual environment.
3. Install dependencies:

   pip install -r requirements.txt

4. Copy `.env.example` to `.env`.
5. Enter the local database connection values in `.env`.
6. Start the API:

   uvicorn main:app --host 127.0.0.1 --port 8000

7. Open:

   http://127.0.0.1:8000

## Security

- Never commit the `.env` file.
- Never store customer data or database passwords in GitHub.
- This application is intended for authorized internal bank employees only.