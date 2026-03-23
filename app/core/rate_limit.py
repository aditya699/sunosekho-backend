import asyncio

# Concurrency semaphores per model to stay within OpenAI rate limits.
#
# gpt-4o-mini-tts: 50,000 TPM, 500 RPM
#   ~1800 tokens/call, ~15-20s per call
#   6 concurrent → ~24 calls/min → ~43,200 TPM (under 50K)
TTS_SEMAPHORE = asyncio.Semaphore(6)

# gpt-5-mini: 500,000 TPM, 500 RPM
#   ~3000-5000 tokens/call (summaries, stories, podcasts)
#   20 concurrent is well within limits
LLM_CONTENT_SEMAPHORE = asyncio.Semaphore(20)

# gpt-5-nano: 200,000 TPM, 500 RPM
#   ~500-1000 tokens/call (title generation only)
#   15 concurrent is well within limits
LLM_TITLE_SEMAPHORE = asyncio.Semaphore(15)

# gpt-4o-mini-realtime-preview: 40,000 TPM, 200 RPM, 1,000 RPD
#   Single quick call per debate session
#   5 concurrent prevents burst issues
REALTIME_SEMAPHORE = asyncio.Semaphore(5)
