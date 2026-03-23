import logging
from azure.ai.documentintelligence.aio import DocumentIntelligenceClient
from azure.core.credentials import AzureKeyCredential
from app.core.config import settings
from app.core.database import log_error

logger = logging.getLogger(__name__)


async def extract_text_from_pdf(file_bytes: bytes) -> str:
    """
    Extract text from a PDF using Azure Document Intelligence.
    Uses the prebuilt-layout model.
    """
    try:
        credential = AzureKeyCredential(settings.AZURE_DOCUMENT_INT)
        async with DocumentIntelligenceClient(
            endpoint=settings.AZURE_DOCUMENT_ENDPOINT,
            credential=credential,
        ) as client:
            poller = await client.begin_analyze_document(
                model_id="prebuilt-layout",
                body=file_bytes,
                content_type="application/pdf",
            )
            result = await poller.result()

        text = result.content if result.content else ""
        logger.info(f"OCR extracted {len(text)} characters from PDF")
        return text

    except Exception as e:
        logger.error(f"OCR extraction failed: {e}")
        await log_error(e, "ocr.extract_text_from_pdf")
        raise
