import logging
import re
import tiktoken
from typing import AsyncIterator
from openai import AsyncOpenAI
from app.core.config import settings
from app.core.database import log_error
from app.core.prompts import (
    get_tts_summary_instructions,
    get_tts_narration_instructions,
    get_tts_podcast_instructions,
)
from app.core.rate_limit import TTS_SEMAPHORE
from app.services.storage import upload_parallel_streams_to_blob, upload_stream_to_blob

logger = logging.getLogger(__name__)

_client: AsyncOpenAI | None = None
_encoder: tiktoken.Encoding | None = None

# TTS token limit is 2000, use 1800 as safe margin
MAX_TTS_TOKENS = 1800

# Regex to extract content from <para> tags (custom tag to avoid HTML confusion)
PARAGRAPH_PATTERN = re.compile(r"<para>(.*?)</para>", re.DOTALL)

# Regex for podcast speaker tags
SPEAKER_PATTERN = re.compile(r"<(speaker[12])>(.*?)</speaker[12]>", re.DOTALL)

# Voice mapping for podcast speakers
VOICE_MAP = {
    "speaker1": "onyx",   # Male voice
    "speaker2": "nova",   # Female voice
}


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
    return _client


def _get_encoder() -> tiktoken.Encoding:
    global _encoder
    if _encoder is None:
        _encoder = tiktoken.get_encoding("cl100k_base")
    return _encoder


def _count_tokens(text: str) -> int:
    """Count tokens in text using tiktoken."""
    return len(_get_encoder().encode(text))


def _extract_paragraphs(text: str) -> list[str]:
    """
    Extract paragraphs from text.
    First tries <para> tags (structured output), then falls back to \\n\\n splitting.
    """
    # Try extracting from <para> tags first
    matches = PARAGRAPH_PATTERN.findall(text)
    if matches:
        paragraphs = [m.strip() for m in matches if m.strip()]
        logger.info(f"Extracted {len(paragraphs)} paragraphs from <para> tags")
        return paragraphs

    # Fallback: split on double newlines
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    logger.info(f"Extracted {len(paragraphs)} paragraphs from newlines (fallback)")
    return paragraphs


def _split_text_into_chunks(text: str, max_tokens: int = MAX_TTS_TOKENS) -> list[str]:
    """
    Split text into chunks that fit within the token limit.
    Uses <para> tags for paragraph detection, falls back to \\n\\n.
    Groups paragraphs into chunks, splits sentences if needed.
    """
    # Check if entire text fits
    clean_text = PARAGRAPH_PATTERN.sub(r"\1", text)  # Remove tags for token count
    if _count_tokens(clean_text) <= max_tokens:
        return [clean_text]

    paragraphs = _extract_paragraphs(text)
    chunks = []
    current_chunk = ""

    for para in paragraphs:
        # Test if adding this paragraph stays under limit
        test_chunk = f"{current_chunk}\n\n{para}".strip() if current_chunk else para

        if _count_tokens(test_chunk) <= max_tokens:
            current_chunk = test_chunk
        else:
            # Save current chunk
            if current_chunk:
                chunks.append(current_chunk)

            # Check if single paragraph exceeds limit
            if _count_tokens(para) > max_tokens:
                # Split by sentences
                sentences = re.split(r"(?<=[.!?])\s+", para)
                current_chunk = ""
                for sentence in sentences:
                    sentence = sentence.strip()
                    if not sentence:
                        continue
                    test_sentence = f"{current_chunk} {sentence}".strip() if current_chunk else sentence
                    if _count_tokens(test_sentence) <= max_tokens:
                        current_chunk = test_sentence
                    else:
                        if current_chunk:
                            chunks.append(current_chunk)
                        current_chunk = sentence
            else:
                current_chunk = para

    if current_chunk:
        chunks.append(current_chunk)

    return chunks


async def generate_audio(
    text: str, language: str, voice: str = "marin"
) -> bytes:
    """
    Convert text to speech using OpenAI gpt-4o-mini-tts.
    Returns MP3 audio bytes.
    """
    try:
        client = _get_client()
        async with TTS_SEMAPHORE:
            async with client.audio.speech.with_streaming_response.create(
                model="gpt-4o-mini-tts",
                voice=voice,
                input=text,
                instructions=get_tts_summary_instructions(language),
            ) as response:
                audio_bytes = await response.read()

        logger.info(f"TTS generated {len(audio_bytes)} bytes of audio")
        return audio_bytes

    except Exception as e:
        logger.error(f"TTS generation failed: {e}")
        await log_error(e, "tts.generate_audio")
        raise


async def _stream_chunked_audio(
    chunks: list[str],
    voice: str,
    instructions: str,
) -> AsyncIterator[bytes]:
    """
    Async generator that streams audio bytes from multiple text chunks.
    Only one chunk's audio in memory at a time (8KB pieces).
    """
    client = _get_client()
    for i, chunk in enumerate(chunks):
        logger.info(f"TTS: Streaming chunk {i + 1}/{len(chunks)} ({_count_tokens(chunk)} tokens)")
        async with client.audio.speech.with_streaming_response.create(
            model="gpt-4o-mini-tts",
            voice=voice,
            input=chunk,
            instructions=instructions,
        ) as response:
            # Yield 8KB pieces - immediately staged to blob, not held in RAM
            async for audio_piece in response.iter_bytes(8192):
                yield audio_piece


async def stream_audio_to_blob(
    text: str,
    language: str,
    voice: str = "marin",
    folder: str = "summaries",
) -> str:
    """
    Generate TTS and stream directly to blob. Handles long text by chunking.
    Memory-efficient: only 8KB in RAM at a time, regardless of audio length.
    Returns URL (not bytes).
    """
    try:
        instructions = get_tts_narration_instructions(language)

        chunks = _split_text_into_chunks(text)
        logger.info(f"TTS: Split text into {len(chunks)} chunk(s)")

        if len(chunks) == 1:
            # Short text - stream directly to blob
            client = _get_client()
            async with TTS_SEMAPHORE:
                async with client.audio.speech.with_streaming_response.create(
                    model="gpt-4o-mini-tts",
                    voice=voice,
                    input=chunks[0],  # Use clean text (tags already removed)
                    instructions=instructions,
                ) as response:
                    blob_url = await upload_stream_to_blob(
                        stream=response.iter_bytes(8192),
                        extension="mp3",
                        content_type="audio/mpeg",
                        folder=folder,
                    )
            logger.info(f"TTS streamed to blob: {blob_url}")
            return blob_url

        # Long text - stream all chunks in parallel to blob
        async def _make_chunk_stream(text: str) -> AsyncIterator[bytes]:
            async with TTS_SEMAPHORE:
                client = _get_client()
                async with client.audio.speech.with_streaming_response.create(
                    model="gpt-4o-mini-tts",
                    voice=voice,
                    input=text,
                    instructions=instructions,
                ) as response:
                    async for piece in response.iter_bytes(8192):
                        yield piece

        streams = [_make_chunk_stream(chunk) for chunk in chunks]
        blob_url = await upload_parallel_streams_to_blob(
            streams=streams,
            extension="mp3",
            content_type="audio/mpeg",
            folder=folder,
        )
        logger.info(f"TTS parallel streamed {len(chunks)} chunks to blob: {blob_url}")
        return blob_url

    except Exception as e:
        logger.error(f"TTS streaming failed: {e}")
        await log_error(e, "tts.stream_audio_to_blob")
        raise


# ============ Multi-Speaker Podcast TTS ============


def parse_podcast_segments(raw_text: str) -> list[dict]:
    """
    Parse podcast dialogue into segments with speaker/voice assignment.

    Example input:
    <speaker1>Welcome to the show!</speaker1>
    <speaker2>Thanks for having me!</speaker2>

    Returns list of dicts: {"speaker": str, "text": str, "voice": str}
    """
    segments = []
    for match in SPEAKER_PATTERN.finditer(raw_text):
        speaker = match.group(1)
        text = match.group(2).strip()
        if text:
            segments.append({
                "speaker": speaker,
                "text": text,
                "voice": VOICE_MAP[speaker],
            })
    return segments


def _split_segment_into_chunks(text: str, max_tokens: int = MAX_TTS_TOKENS) -> list[str]:
    """
    Split a single segment into chunks if it exceeds token limit.
    Splits by sentences to maintain natural breaks.
    """
    if _count_tokens(text) <= max_tokens:
        return [text]

    # Split by sentences
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks = []
    current_chunk = ""

    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        test_chunk = f"{current_chunk} {sentence}".strip() if current_chunk else sentence
        if _count_tokens(test_chunk) <= max_tokens:
            current_chunk = test_chunk
        else:
            if current_chunk:
                chunks.append(current_chunk)
            current_chunk = sentence

    if current_chunk:
        chunks.append(current_chunk)

    return chunks


async def _stream_multi_speaker_audio(
    segments: list[dict],
    language: str,
) -> AsyncIterator[bytes]:
    """
    Async generator that streams audio for multiple speakers.
    Handles token limits per segment by chunking if needed.
    Yields 8KB pieces for memory efficiency.
    """
    client = _get_client()

    for i, segment in enumerate(segments):
        voice = segment["voice"]
        text = segment["text"]
        speaker = segment["speaker"]

        logger.info(f"TTS: Processing segment {i + 1}/{len(segments)} ({speaker}, {_count_tokens(text)} tokens)")

        instructions = get_tts_podcast_instructions(language)

        # Check if segment needs chunking
        chunks = _split_segment_into_chunks(text)

        for chunk in chunks:
            async with client.audio.speech.with_streaming_response.create(
                model="gpt-4o-mini-tts",
                voice=voice,
                input=chunk,
                instructions=instructions,
            ) as response:
                async for audio_piece in response.iter_bytes(8192):
                    yield audio_piece


async def stream_podcast_to_blob(
    raw_dialogue: str,
    language: str,
) -> str:
    """
    Generate multi-speaker podcast audio and stream to blob storage.

    Args:
        raw_dialogue: LLM output with <speaker1>/<speaker2> tags
        language: Target language for TTS instructions

    Returns:
        Public URL of the uploaded audio file
    """
    try:
        # Parse dialogue into speaker segments
        segments = parse_podcast_segments(raw_dialogue)

        if not segments:
            raise ValueError("No valid speaker segments found in dialogue")

        logger.info(f"TTS: Podcast has {len(segments)} speaker segments")

        instructions = get_tts_podcast_instructions(language)

        # Each segment becomes a parallel stream (sub-chunks handled sequentially within)
        async def _make_segment_stream(segment: dict) -> AsyncIterator[bytes]:
            client = _get_client()
            chunks = _split_segment_into_chunks(segment["text"])
            for chunk in chunks:
                async with TTS_SEMAPHORE:
                    async with client.audio.speech.with_streaming_response.create(
                        model="gpt-4o-mini-tts",
                        voice=segment["voice"],
                        input=chunk,
                        instructions=instructions,
                    ) as response:
                        async for piece in response.iter_bytes(8192):
                            yield piece

        streams = [_make_segment_stream(seg) for seg in segments]
        blob_url = await upload_parallel_streams_to_blob(
            streams=streams,
            extension="mp3",
            content_type="audio/mpeg",
            folder="podcasts",
        )

        logger.info(f"TTS parallel streamed podcast ({len(segments)} segments) to blob: {blob_url}")
        return blob_url

    except Exception as e:
        logger.error(f"Podcast TTS streaming failed: {e}")
        await log_error(e, "tts.stream_podcast_to_blob")
        raise
