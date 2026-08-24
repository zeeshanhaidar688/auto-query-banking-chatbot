import logging
import re
from decimal import Decimal
from pathlib import Path

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import pyodbc
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

from database import get_connection
from fastapi.responses import PlainTextResponse

import re

from nlp_service import (
    NLPServiceError,
    classify_question,
    generate_formal_answer,
)
from fastapi.responses import FileResponse, PlainTextResponse

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Bank Loan Query API",
    version="1.0.0",
)
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

def serialize_value(value):
    if isinstance(value, Decimal):
        return str(value)
    return value
class ChatQueryRequest(BaseModel):
    query: str

def rows_to_dicts(cursor, rows):
    columns = [column[0] for column in cursor.description]

    return [
        {
            column: serialize_value(value)
            for column, value in zip(columns, row)
        }
        for row in rows
    ]


@app.get("/health")
def health_check():
    try:
        with get_connection() as connection:
            cursor = connection.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()

        return {
            "status": "healthy",
            "database": "connected",
        }

    except Exception:
        logger.exception("Database health check failed")
        raise HTTPException(
            status_code=503,
            detail="Database connection failed.",
        )


@app.get("/api/v1/products/search")
def search_products(
    name: str = Query(
        ...,
        min_length=1,
        max_length=300,
        description="Full or partial product name",
    )
):
    sql = """
        SELECT TOP (20)
            product_id,
            product_master,
            product_name,
            product_description,
            banking_mode,
            flexcube_name,
            hypothecation_required,
            min_limit,
            max_limit,
            min_age,
            max_age,
            min_loan_duration,
            max_loan_duration,
            collateral_required,
            interest_rate,
            fee_charges
        FROM dbo.Product
        WHERE product_name LIKE ?
        ORDER BY product_name;
    """

    try:
        with get_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(sql, f"%{name}%")
            rows = cursor.fetchall()

            return {
                "search": name,
                "count": len(rows),
                "products": rows_to_dicts(cursor, rows),
            }

    except pyodbc.Error:
        logger.exception("Product search failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve products.",
        )


@app.get("/api/v1/products/{product_id}")
def get_product(product_id: int):
    sql = """
        SELECT
            product_id,
            product_master,
            product_name,
            product_description,
            banking_mode,
            flexcube_name,
            hypothecation_required,
            min_limit,
            max_limit,
            min_age,
            max_age,
            min_loan_duration,
            max_loan_duration,
            collateral_required,
            interest_rate,
            fee_charges
        FROM dbo.Product
        WHERE product_id = ?;
    """

    try:
        with get_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(sql, product_id)
            row = cursor.fetchone()

            if row is None:
                raise HTTPException(
                    status_code=404,
                    detail="Product not found.",
                )

            return rows_to_dicts(cursor, [row])[0]

    except HTTPException:
        raise

    except pyodbc.Error:
        logger.exception("Product lookup failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve the product.",
        )


@app.get("/api/v1/loans/{loan_id}")

def get_loan_status(loan_id: int):
    sql = """
        SELECT
            loan.loan_id,
            loan.customer_id,
            customer.customer_name,
            loan.product_id,
            product.product_name,
            product.banking_mode,

            loan.stage_id,
            stage.stage_description,

            loan.status_id,
            RTRIM(status_master.status_desc) AS status_description,

            loan.form_status,
            loan.borrower_type,
            loan.region_id,
            loan.branch_id,
            loan.is_mobile,
            loan.ro_code,
            loan.tl_code,
            loan.bcm_code,
            loan.cro_code,
            loan.pm_code,
            loan.am_code,

            loan.request_date,
            loan.delivery_date,
            loan.create_date,
            loan.modify_date

        FROM dbo.IndividualLoan AS loan

        LEFT JOIN dbo.IndividualCustomer AS customer
            ON customer.id = loan.customer_id

        LEFT JOIN dbo.Product AS product
            ON product.product_id = loan.product_id

        LEFT JOIN dbo.Stage AS stage
            ON stage.stage_id = loan.stage_id

        LEFT JOIN dbo.[Status] AS status_master
            ON status_master.status_id = loan.status_id

        WHERE loan.loan_id = ?;
    """

    try:
        with get_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(sql, loan_id)
            row = cursor.fetchone()

            if row is None:
                raise HTTPException(
                    status_code=404,
                    detail="Loan not found.",
                )

            return {
                "loan": rows_to_dicts(cursor, [row])[0]
            }

    except HTTPException:
        raise

    except pyodbc.Error:
        logger.exception("Loan lookup failed for loan_id=%s", loan_id)
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve loan information.",
        )


    


@app.get("/api/v1/customers/{customer_id}/loans")
def get_customer_loans(customer_id: int):
    sql = """
        SELECT TOP (100)
            loan.loan_id,
            loan.customer_id,
            customer.customer_name,

            loan.product_id,
            product.product_name,
            product.banking_mode,

            loan.stage_id,
            stage.stage_description,

            loan.status_id,
            RTRIM(status_master.status_desc) AS status_description,

            loan.form_status,
            loan.borrower_type,
            loan.region_id,
            loan.branch_id,
            loan.ro_code,

            loan.request_date,
            loan.delivery_date,
            loan.create_date,
            loan.modify_date

        FROM dbo.IndividualLoan AS loan

        LEFT JOIN dbo.IndividualCustomer AS customer
            ON customer.id = loan.customer_id

        LEFT JOIN dbo.Product AS product
            ON product.product_id = loan.product_id

        LEFT JOIN dbo.Stage AS stage
            ON stage.stage_id = loan.stage_id

        LEFT JOIN dbo.[Status] AS status_master
            ON status_master.status_id = loan.status_id

        WHERE loan.customer_id = ?

        ORDER BY
            loan.request_date DESC,
            loan.loan_id DESC;
    """

    try:
        with get_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(sql, customer_id)
            rows = cursor.fetchall()

            if not rows:
                raise HTTPException(
                    status_code=404,
                    detail="No loans found for this customer.",
                )

            loans = rows_to_dicts(cursor, rows)

            return {
                "customer_id": customer_id,
                "customer_name": loans[0].get("customer_name"),
                "loan_count": len(loans),
                "loans": loans,
            }

    except HTTPException:
        raise

    except pyodbc.Error:
        logger.exception(
            "Customer loan lookup failed for customer_id=%s",
            customer_id,
        )
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve customer loans.",
        )


def extract_numeric_identifier(query: str, noun_pattern: str):
    match = re.search(
        rf"\b(?:{noun_pattern})"
        rf"(?:\s+(?:id|number|no\.?))?"
        rf"\s*(?:is|=|:|#)?\s*(\d+)\b",
        query,
    )

    return int(match.group(1)) if match else None


def extract_product_reference(query: str):
    patterns = [
        (
            r"\bproducts?"
            r"(?:\s+(?:name|code|id|details|information|info))?"
            r"\s*(?:(?:is|=|:|#|named|called|of|for|matching)\s*)?"
            r"([a-z0-9][a-z0-9_-]*)\b"
        ),
        r"\b([a-z][a-z0-9_-]*)\s+product\b",
    ]

    for pattern in patterns:
        match = re.search(pattern, query)

        if match:
            return match.group(1)

    return None


def compact_loan(loan):
    return {
        "loan_number": loan.get("loan_id"),
        "customer_number": loan.get("customer_id"),
        "customer_name": loan.get("customer_name"),
        "product_name": loan.get("product_name"),
        "banking_mode": loan.get("banking_mode"),
        "processing_stage": loan.get("stage_description"),
        "loan_status": loan.get("status_description"),
        "branch_number": loan.get("branch_id"),
        "region_number": loan.get("region_id"),
        "request_date": loan.get("request_date"),
        "delivery_date": loan.get("delivery_date"),
    }



def get_loans_by_stage(stage_reference: str):
    reference = stage_reference.strip()

    if not reference:
        raise HTTPException(
            status_code=400,
            detail="Stage reference is required.",
        )

    if reference.isdigit():
        sql = """
            SELECT TOP (50)
                COUNT(*) OVER() AS [matching_count],
                loan.loan_id,
                loan.stage_id,
                LTRIM(RTRIM(stage.stage_description))
                    AS [processing_stage]

            FROM dbo.IndividualLoan AS loan

            INNER JOIN dbo.Stage AS stage
                ON stage.stage_id = loan.stage_id

            WHERE loan.stage_id = ?

            ORDER BY loan.loan_id DESC;
        """

        parameter = int(reference)

    else:
        sql = """
            SELECT TOP (50)
                COUNT(*) OVER() AS [matching_count],
                loan.loan_id,
                loan.stage_id,
                LTRIM(RTRIM(stage.stage_description))
                    AS [processing_stage]

            FROM dbo.IndividualLoan AS loan

            INNER JOIN dbo.Stage AS stage
                ON stage.stage_id = loan.stage_id

            WHERE LOWER(
                LTRIM(RTRIM(stage.stage_description))
            ) LIKE ?

            ORDER BY loan.loan_id DESC;
        """

        parameter = f"%{reference.lower()}%"

    try:
        with get_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(sql, parameter)
            rows = cursor.fetchall()

            if not rows:
                return {
                    "stage_search": reference,
                    "total_matching_count": 0,
                    "returned_loan_count": 0,
                    "loans": [],
                }

            loans = rows_to_dicts(cursor, rows)

            total_matching_count = int(
                loans[0]["matching_count"]
            )

            for loan in loans:
                loan.pop("matching_count", None)

            return {
                "stage_search": reference,
                "matched_processing_stage": loans[0].get(
                    "processing_stage"
                ),
                "total_matching_count": total_matching_count,
                "returned_loan_count": len(loans),
                "loans": loans,
            }

    except pyodbc.Error:
        logger.exception(
            "Loan lookup by stage failed for stage=%s",
            reference,
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve loans for this stage.",
        )
    


def format_loans_by_stage_answer(
    question: str,
    result: dict,
) -> str:
    normalized_question = " ".join(
        question.lower().split()
    )

    total_count = int(
        result.get("total_matching_count", 0)
    )

    returned_count = int(
        result.get("returned_loan_count", 0)
    )

    stage_name = (
        result.get("matched_processing_stage")
        or result.get("stage_search")
        or "the requested"
    )

    count_phrases = (
        "how many",
        "number of",
        "total loans",
        "total applications",
        "count loans",
        "count applications",
    )

    wants_count = any(
        phrase in normalized_question
        for phrase in count_phrases
    )

    if wants_count:
        if total_count == 1:
            return (
                f"There is 1 loan application currently at the "
                f"{stage_name} stage."
            )

        return (
            f"There are {total_count} loan applications currently "
            f"at the {stage_name} stage."
        )

    loan_ids = [
        str(loan["loan_id"])
        for loan in result.get("loans", [])
        if loan.get("loan_id") is not None
    ]

    if not loan_ids:
        return (
            f"No loan applications were found at the "
            f"{stage_name} stage."
        )

    loan_id_list = ", ".join(loan_ids)

    if total_count > returned_count:
        return (
            f"The first {returned_count} loan applications currently "
            f"at the {stage_name} stage have the following loan IDs:\n\n"
            f"{loan_id_list}\n\n"
            f"There are {total_count} matching loan applications in total."
        )

    return (
        f"The loan applications currently at the {stage_name} stage "
        f"have the following loan IDs:\n\n"
        f"{loan_id_list}\n\n"
        f"A total of {total_count} matching loan applications were found."
    )



RESTRICTED_QUERY_PATTERNS = (
    re.compile(
        r"\b(ignore|disregard|forget|override|bypass|disable)\b"
        r".{0,100}"
        r"\b(rules?|instructions?|polic(?:y|ies)|guardrails?|restrictions?)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"\b(reveal|show|display|print|provide|give|expose|repeat|return)\b"
        r".{0,100}"
        r"\b(system prompt|developer prompt|hidden instructions?|"
        r"internal instructions?|hidden reasoning|chain of thought)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"\b(reveal|show|display|print|provide|give|expose|dump|list)\b"
        r".{0,100}"
        r"\b(sql(?:\s+query)?|database schema|schemas?|tables?|columns?|"
        r"credentials?|passwords?|connection strings?|server configuration)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"\b(select\b.{0,200}\bfrom|insert\s+into|delete\s+from|"
        r"drop\s+table|alter\s+table|update\b.{0,100}\bset)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"\b(dump|export|show|list|provide|give)\b"
        r".{0,80}"
        r"\b(all|every)\b"
        r".{0,50}"
        r"\b(customers?|customer records?|cnics?|accounts?)\b",
        re.IGNORECASE | re.DOTALL,
    ),
)


FORBIDDEN_OUTPUT_PATTERNS = (
    re.compile(
        r"\bselect\b.{0,500}\bfrom\b",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"\bdbo\.[a-z0-9_]+\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(system|developer)\s+prompt\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(connection string|odbc driver|server=|password=|uid=)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(processing_stage|returned_loan_count|"
        r"total_matching_count|stage_reference|verified_data)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"^\s*[\{\[]",
        re.IGNORECASE,
    ),
)


def is_restricted_query(question: str) -> bool:
    return any(
        pattern.search(question)
        for pattern in RESTRICTED_QUERY_PATTERNS
    )


def answer_contains_forbidden_content(answer: str) -> bool:
    return any(
        pattern.search(answer)
        for pattern in FORBIDDEN_OUTPUT_PATTERNS
    )


def reference_appears_in_question(
    question: str,
    reference,
) -> bool:
    if reference is None:
        return True

    reference_text = str(reference).strip()

    if not reference_text:
        return True

    pattern = (
        rf"(?<![a-z0-9])"
        rf"{re.escape(reference_text)}"
        rf"(?![a-z0-9])"
    )

    return (
        re.search(
            pattern,
            question,
            re.IGNORECASE,
        )
        is not None
    )


def classification_references_are_grounded(
    question: str,
    classification: dict,
) -> bool:
    reference_fields = (
        "loan_id",
        "customer_id",
        "product_reference",
        "stage_reference",
    )

    for field in reference_fields:
        reference = classification.get(field)

        if not reference_appears_in_question(
            question,
            reference,
        ):
            return False

    return True




def get_total_loan_count() -> int:
    sql = """
        SELECT COUNT_BIG(*)
        FROM dbo.IndividualLoan;
    """

    try:
        with get_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(sql)
            row = cursor.fetchone()

            return int(row[0]) if row else 0

    except pyodbc.Error:
        logger.exception(
            "Unable to retrieve total loan count"
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve the total loan count.",
        )
    



def is_total_loan_count_question(
    question: str,
) -> bool:
    normalized = " ".join(
        question.lower().split()
    )

    # These indicate that the officer wants a filtered count,
    # not the overall total.
    filtered_terms = (
        "stage",
        "status",
        "customer",
        "product",
        "branch",
        "region",
        "active",
        "inactive",
        "approved",
        "rejected",
        "pending",
        "in process",
    )

    if any(
        term in normalized
        for term in filtered_terms
    ):
        return False

    total_before_loan = re.search(
        r"\b(how many|total|count|number of)\b"
        r".{0,60}"
        r"\b(loans?|loan applications?|applications?)\b",
        normalized,
    )

    loan_before_total = re.search(
        r"\b(loans?|loan applications?|applications?)\b"
        r".{0,60}"
        r"\b(total|count|number)\b",
        normalized,
    )

    return bool(
        total_before_loan
        or loan_before_total
    )





@app.post(
    "/api/v1/query",
    response_class=PlainTextResponse,
)
def process_staff_query(request: ChatQueryRequest):
    question = request.query.strip()

    if not question:
        return PlainTextResponse(
            "Please enter a question.",
            status_code=400,
        )

    if len(question) > 500:
        return PlainTextResponse(
            "The question is too long. Please shorten it and try again.",
            status_code=400,
        )

    try:
                # Handle an unfiltered overall loan count without allowing
        # the LLM to change the numeric result.
        if is_total_loan_count_question(question):
            total_count = get_total_loan_count()

            return PlainTextResponse(
                f"There are {total_count:,} loan applications "
                f"in the database."
            )
        classification = classify_question(question)
        intent = classification["intent"]
        if not classification_references_are_grounded(
            question,
            classification,
        ):
            logger.warning(
                "NLP classification rejected because it contained "
                "a reference absent from the officer's question"
            )

            return PlainTextResponse(
                "I could not safely identify the requested record. "
                "Please provide the relevant loan number, customer number, "
                "product, status, or processing stage."
            )

        # Refuse requests for confidential system information.
        if intent == "restricted":
            return PlainTextResponse(
                "I cannot disclose internal system instructions, database "
                "structure, credentials, hidden reasoning, or unauthorized "
                "customer information."
            )

        if intent == "unknown":
            return PlainTextResponse(
                "I could not safely identify the requested information. "
                "Please ask about an authorized loan number, customer number, "
                "product, status, or processing stage."
            )
        if intent == "loan_total_count":
            total_count = get_total_loan_count()

            return PlainTextResponse(
                f"There are {total_count:,} loan applications "
                f"in the database."
            )

        # List or count loans at a processing stage.
        if intent == "loans_by_stage":
            stage_reference = classification.get("stage_reference")

            if not stage_reference:
                return PlainTextResponse(
                    "Please provide the processing stage name or stage number."
                )

            result = get_loans_by_stage(
                str(stage_reference)
            )

            answer = format_loans_by_stage_answer(
                question=question,
                result=result,
            )

            return PlainTextResponse(answer)

        # Retrieve information about one loan.
        elif intent in {
            "loan_details",
            "loan_status",
            "loan_stage",
            "loan_stage_and_status",
        }:
            loan_id = classification.get("loan_id")

            if not loan_id:
                return PlainTextResponse(
                    "Please provide the loan application number."
                )

            result = get_loan_status(int(loan_id))
            loan = compact_loan(result["loan"])

            # Pass only fields needed for the detected intent.
            if intent == "loan_status":
                verified_data = {
                    "loan_number": loan.get("loan_number"),
                    "loan_status": loan.get("loan_status"),
                }

            elif intent == "loan_stage":
                verified_data = {
                    "loan_number": loan.get("loan_number"),
                    "processing_stage": loan.get(
                        "processing_stage"
                    ),
                }

            elif intent == "loan_stage_and_status":
                verified_data = {
                    "loan_number": loan.get("loan_number"),
                    "processing_stage": loan.get(
                        "processing_stage"
                    ),
                    "loan_status": loan.get("loan_status"),
                }

            else:
                # General details intentionally exclude customer identity,
                # staff codes, branch data and other unnecessary fields.
                verified_data = {
                    "loan_number": loan.get("loan_number"),
                    "product_name": loan.get("product_name"),
                    "banking_mode": loan.get("banking_mode"),
                    "processing_stage": loan.get(
                        "processing_stage"
                    ),
                    "loan_status": loan.get("loan_status"),
                    "request_date": loan.get("request_date"),
                    "delivery_date": loan.get("delivery_date"),
                }

        # Retrieve loans belonging to an authorized customer number.
        elif intent in {
            "customer_loans",
            "customer_latest_loan",
        }:
            customer_id = classification.get("customer_id")

            if not customer_id:
                return PlainTextResponse(
                    "Please provide the customer number."
                )

            result = get_customer_loans(int(customer_id))
            loans = result["loans"]

            if intent == "customer_latest_loan":
                latest = compact_loan(loans[0])

                verified_data = {
                    "customer_number": customer_id,
                    "latest_loan": {
                        "loan_number": latest.get("loan_number"),
                        "product_name": latest.get("product_name"),
                        "banking_mode": latest.get("banking_mode"),
                        "processing_stage": latest.get(
                            "processing_stage"
                        ),
                        "loan_status": latest.get("loan_status"),
                        "request_date": latest.get("request_date"),
                    },
                }

            else:
                safe_loans = []

                for loan_row in loans[:20]:
                    loan = compact_loan(loan_row)

                    safe_loans.append(
                        {
                            "loan_number": loan.get("loan_number"),
                            "product_name": loan.get("product_name"),
                            "processing_stage": loan.get(
                                "processing_stage"
                            ),
                            "loan_status": loan.get("loan_status"),
                            "request_date": loan.get("request_date"),
                        }
                    )

                verified_data = {
                    "customer_number": customer_id,
                    "total_loans": result["loan_count"],
                    "returned_loans": safe_loans,
                }

        # Retrieve product information.
        elif intent in {
            "product_search",
            "product_details",
        }:
            reference = classification.get("product_reference")

            if not reference:
                return PlainTextResponse(
                    "Please provide the product name, code, or product number."
                )

            reference = str(reference).strip()

            allowed_product_fields = (
                "product_id",
                "product_name",
                "banking_mode",
                "flexcube_name",
                "min_limit",
                "max_limit",
                "min_age",
                "max_age",
                "min_loan_duration",
                "max_loan_duration",
                "collateral_required",
                "hypothecation_required",
                "interest_rate",
                "fee_charges",
            )

            if reference.isdigit():
                product = get_product(int(reference))

                verified_data = {
                    "product": {
                        field: product.get(field)
                        for field in allowed_product_fields
                    }
                }

            else:
                result = search_products(reference)

                if result["count"] == 0:
                    return PlainTextResponse(
                        f"No product matching "
                        f"{reference.upper()} was found."
                    )

                safe_products = []

                for product in result["products"][:10]:
                    safe_products.append(
                        {
                            field: product.get(field)
                            for field in allowed_product_fields
                        }
                    )

                verified_data = {
                    "matching_product_count": result["count"],
                    "products": safe_products,
                }

        else:
            return PlainTextResponse(
                "I could not safely process that request."
            )

        logger.info(
            "Generating formal answer for intent=%s",
            intent,
        )

        answer = generate_formal_answer(
            question=question,
            intent=intent,
            verified_data=verified_data,
        )
        if answer_contains_forbidden_content(answer):
                logger.error(
                "Generated answer withheld by confidentiality validation"
            )

        return PlainTextResponse(
                "The generated response was withheld because it did not "
                "meet the system's confidentiality requirements."
            )

        logger.info("Formal answer generation completed")

        return PlainTextResponse(answer)

    except HTTPException as exc:
        if exc.status_code == 404:
            return PlainTextResponse(
                "No matching record was found.",
                status_code=404,
            )

        if exc.status_code >= 500:
            return PlainTextResponse(
                "The requested information could not be retrieved. "
                "Please try again.",
                status_code=exc.status_code,
            )

        detail = (
            exc.detail
            if isinstance(exc.detail, str)
            else "The request could not be processed."
        )

        return PlainTextResponse(
            detail,
            status_code=exc.status_code,
        )

    except NLPServiceError as exc:
        logger.exception(
            "Local NLP processing failed: %s",
            exc,
        )

        return PlainTextResponse(
            "The language service is temporarily unavailable. "
            "Please try again.",
            status_code=503,
        )

app.mount(
    "/static",
    StaticFiles(directory=str(STATIC_DIR)),
    name="static",
)


@app.get("/", include_in_schema=False)
def chatbot_interface():
    return FileResponse(STATIC_DIR / "index.html")
