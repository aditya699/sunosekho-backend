import asyncio
import uuid
import logging
from typing import AsyncIterator
from azure.storage.blob.aio import BlobServiceClient
from azure.storage.blob import BlobBlock, ContentSettings
from app.core.config import settings
from app.core.database import log_error

logger = logging.getLogger(__name__)


def _get_connection_string() -> str:
    return (
        f"DefaultEndpointsProtocol=https;"
        f"AccountName={settings.BLOB_ACCOUNT_NAME};"
        f"AccountKey={settings.BLOB_KEY};"
        f"EndpointSuffix=core.windows.net"
    )


async def delete_blob_by_url(url: str) -> bool:
    """
    Delete a blob by its full Azure URL. Best-effort — returns False on failure.
    URL format: https://{account}.blob.core.windows.net/{container}/{blob_name}
    """
    try:
        prefix = f"https://{settings.BLOB_ACCOUNT_NAME}.blob.core.windows.net/{settings.BLOB_CONTAINER}/"
        if not url.startswith(prefix):
            logger.warning(f"Blob URL doesn't match expected prefix: {url}")
            return False

        blob_name = url[len(prefix):]

        async with BlobServiceClient.from_connection_string(_get_connection_string()) as blob_service:
            blob_client = blob_service.get_blob_client(
                container=settings.BLOB_CONTAINER, blob=blob_name
            )
            await blob_client.delete_blob()

        logger.info(f"Deleted blob: {blob_name}")
        return True

    except Exception as e:
        logger.warning(f"Failed to delete blob {url}: {e}")
        return False


async def upload_file(
    file_bytes: bytes, filename: str, content_type: str, folder: str = ""
) -> str:
    """
    Upload a file to Azure Blob Storage.
    Returns the public blob URL.
    """
    try:
        ext = filename.rsplit(".", 1)[-1] if "." in filename else ""
        blob_name = f"{folder}/{uuid.uuid4().hex}.{ext}" if folder else f"{uuid.uuid4().hex}.{ext}"
        blob_name = blob_name.lstrip("/")

        async with BlobServiceClient.from_connection_string(_get_connection_string()) as blob_service:
            blob_client = blob_service.get_blob_client(
                container=settings.BLOB_CONTAINER, blob=blob_name
            )
            await blob_client.upload_blob(
                file_bytes, content_type=content_type, overwrite=True
            )

        url = (
            f"https://{settings.BLOB_ACCOUNT_NAME}.blob.core.windows.net"
            f"/{settings.BLOB_CONTAINER}/{blob_name}"
        )
        logger.info(f"Uploaded blob: {blob_name}")
        return url

    except Exception as e:
        logger.error(f"Blob upload failed: {e}")
        await log_error(e, "storage.upload_file", {"filename": filename})
        raise


async def upload_stream_to_blob(
    stream: AsyncIterator[bytes],
    extension: str = "mp3",
    content_type: str = "audio/mpeg",
    folder: str = "",
) -> str:
    """
    Stream directly to Azure Blob Storage using block staging.
    Each chunk is uploaded immediately, only block IDs kept in RAM.
    Returns public URL.
    """
    try:
        blob_name = f"{folder}/{uuid.uuid4().hex}.{extension}" if folder else f"{uuid.uuid4().hex}.{extension}"
        blob_name = blob_name.lstrip("/")

        async with BlobServiceClient.from_connection_string(_get_connection_string()) as blob_service:
            blob_client = blob_service.get_blob_client(
                container=settings.BLOB_CONTAINER, blob=blob_name
            )

            # Stage blocks one at a time (each chunk uploaded immediately)
            block_list = []
            block_num = 0
            async for chunk in stream:
                block_id = f"{block_num:06d}"  # "000000", "000001", etc.
                await blob_client.stage_block(block_id, data=chunk)
                block_list.append(BlobBlock(block_id=block_id))
                block_num += 1

            # Commit all blocks into final blob
            await blob_client.commit_block_list(
                block_list,
                content_settings=ContentSettings(content_type=content_type),
            )

        url = f"https://{settings.BLOB_ACCOUNT_NAME}.blob.core.windows.net/{settings.BLOB_CONTAINER}/{blob_name}"
        logger.info(f"Streamed blob ({block_num} blocks): {blob_name}")
        return url

    except Exception as e:
        logger.error(f"Blob stream upload failed: {e}")
        await log_error(e, "storage.upload_stream_to_blob", {"folder": folder})
        raise


async def _stage_stream_blocks(
    blob_client,
    stream: AsyncIterator[bytes],
    prefix: str,
) -> list[BlobBlock]:
    block_list = []
    block_num = 0
    async for chunk in stream:
        block_id = f"{prefix}_{block_num:06d}"
        await blob_client.stage_block(block_id, data=chunk)
        block_list.append(BlobBlock(block_id=block_id))
        block_num += 1
    return block_list


async def upload_parallel_streams_to_blob(
    streams: list[AsyncIterator[bytes]],
    extension: str = "mp3",
    content_type: str = "audio/mpeg",
    folder: str = "",
) -> str:
    """
    Stream multiple sources to a single Azure blob in parallel.
    Each stream stages blocks with a unique prefix concurrently.
    Final commit assembles blocks in stream order (stream 0 first, then 1, etc.).
    Memory-efficient: only 8KB per stream in RAM at a time.
    Returns public URL.
    """
    try:
        blob_name = f"{folder}/{uuid.uuid4().hex}.{extension}" if folder else f"{uuid.uuid4().hex}.{extension}"
        blob_name = blob_name.lstrip("/")

        async with BlobServiceClient.from_connection_string(_get_connection_string()) as blob_service:
            blob_client = blob_service.get_blob_client(
                container=settings.BLOB_CONTAINER, blob=blob_name
            )

            tasks = [
                _stage_stream_blocks(blob_client, stream, f"{i:03d}")
                for i, stream in enumerate(streams)
            ]
            all_block_lists = await asyncio.gather(*tasks)

            ordered_blocks = []
            for block_list in all_block_lists:
                ordered_blocks.extend(block_list)

            await blob_client.commit_block_list(
                ordered_blocks,
                content_settings=ContentSettings(content_type=content_type),
            )

        total_blocks = sum(len(bl) for bl in all_block_lists)
        url = f"https://{settings.BLOB_ACCOUNT_NAME}.blob.core.windows.net/{settings.BLOB_CONTAINER}/{blob_name}"
        logger.info(f"Parallel streamed blob ({len(streams)} streams, {total_blocks} blocks): {blob_name}")
        return url

    except Exception as e:
        logger.error(f"Parallel blob stream upload failed: {e}")
        await log_error(e, "storage.upload_parallel_streams_to_blob", {"folder": folder})
        raise
