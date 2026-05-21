"""OpenAI MCP server.

Exposes OpenAI's capabilities to Claude as MCP tools. The headline tool is
``analyze_image`` (vision / image analysis via the Responses API); the rest cover
the OpenAI endpoints that are most useful from inside a chat: text generation,
image generation, transcription, text-to-speech, embeddings, content moderation,
and model listing.
"""

from __future__ import annotations

import base64
import datetime as _dt
import json
import mimetypes
import os
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from openai import OpenAI

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Load .env from the project root regardless of the launcher's cwd.
load_dotenv(PROJECT_ROOT / ".env")

# Model defaults (each overridable via env). Defaults track the latest models
# available as of this writing; override any of them in .env if your key differs.
VISION_MODEL = os.getenv("OPENAI_VISION_MODEL", "gpt-5.5")
TEXT_MODEL = os.getenv("OPENAI_TEXT_MODEL", "gpt-5.5")
IMAGE_MODEL = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-2")
TRANSCRIBE_MODEL = os.getenv("OPENAI_TRANSCRIBE_MODEL", "gpt-4o-transcribe")
TTS_MODEL = os.getenv("OPENAI_TTS_MODEL", "gpt-4o-mini-tts")
EMBED_MODEL = os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small")
MODERATION_MODEL = os.getenv("OPENAI_MODERATION_MODEL", "omni-moderation-latest")

mcp = FastMCP("openai")

_client: OpenAI | None = None


def _get_client() -> OpenAI:
    """Lazily build the OpenAI client so the server can start without a key."""
    global _client
    if _client is None:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is not set. Add it to the .env file in the project "
                "root or pass it in the MCP server's env config."
            )
        base_url = os.getenv("OPENAI_BASE_URL") or None
        _client = OpenAI(api_key=api_key, base_url=base_url)
    return _client


def _output_dir() -> Path:
    """Resolve the directory used for generated media (images/audio)."""
    configured = os.getenv("OPENAI_OUTPUT_DIR", "outputs")
    path = Path(configured)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    path.mkdir(parents=True, exist_ok=True)
    return path


def _timestamp() -> str:
    return _dt.datetime.now().strftime("%Y%m%d-%H%M%S")


def _to_image_url(image: str) -> str:
    """Turn a URL, data URL, or local file path into an image_url value.

    Local files are read and base64-encoded into a data URL so the model can
    see images that never leave the user's machine.
    """
    image = image.strip()
    if image.startswith(("http://", "https://", "data:")):
        return image

    path = Path(image).expanduser()
    if not path.is_file():
        raise FileNotFoundError(
            f"Image not found: {image!r}. Pass a public URL, a data: URL, or a "
            f"path to a local image file."
        )
    mime, _ = mimetypes.guess_type(str(path))
    mime = mime or "image/png"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


# --------------------------------------------------------------------------- #
# Tools
# --------------------------------------------------------------------------- #


@mcp.tool()
def analyze_image(
    image: str,
    prompt: str = "Describe this image in detail. Note any text, objects, people, and notable context.",
    model: str | None = None,
    detail: Literal["auto", "low", "high"] = "auto",
) -> str:
    """Analyze an image with an OpenAI vision model and return a text answer.

    Args:
        image: A public image URL, a ``data:`` URL, or a path to a local image file
            (png/jpg/webp/gif). Local files are read and sent inline.
        prompt: What you want to know about the image (e.g. "transcribe the text",
            "is this a cat or dog?", "describe the chart").
        model: Vision-capable model to use. Defaults to the OPENAI_VISION_MODEL env
            value (currently ``%s``).
        detail: Image fidelity. "high" costs more tokens but resolves fine detail;
            "low" is cheaper/faster; "auto" lets the model decide.

    Returns:
        The model's textual analysis of the image.
    """ % VISION_MODEL
    try:
        client = _get_client()
        image_url = _to_image_url(image)
        response = client.responses.create(
            model=model or VISION_MODEL,
            input=[
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": prompt},
                        {"type": "input_image", "image_url": image_url, "detail": detail},
                    ],
                }
            ],
        )
        return response.output_text or "(model returned no text)"
    except Exception as exc:  # noqa: BLE001 - surface a readable message to Claude
        return f"Error analyzing image: {exc}"


@mcp.tool()
def ask(
    prompt: str,
    system: str | None = None,
    model: str | None = None,
) -> str:
    """Generate text with an OpenAI model (general Q&A / completion).

    Args:
        prompt: The user prompt / question.
        system: Optional system instructions to steer style or role.
        model: Model to use. Defaults to OPENAI_TEXT_MODEL (currently ``%s``).

    Returns:
        The model's text response.
    """ % TEXT_MODEL
    try:
        client = _get_client()
        kwargs: dict = {"model": model or TEXT_MODEL, "input": prompt}
        if system:
            kwargs["instructions"] = system
        response = client.responses.create(**kwargs)
        return response.output_text or "(model returned no text)"
    except Exception as exc:  # noqa: BLE001
        return f"Error generating text: {exc}"


@mcp.tool()
def generate_image(
    prompt: str,
    model: str | None = None,
    size: str = "1024x1024",
    quality: str = "auto",
    n: int = 1,
) -> str:
    """Generate image(s) from a text prompt and save them to the output directory.

    Args:
        prompt: Description of the image to create.
        model: Image model. Defaults to OPENAI_IMAGE_MODEL (currently ``%s``).
        size: e.g. "1024x1024", "1536x1024" (landscape), "1024x1536" (portrait), or "auto".
        quality: "low", "medium", "high", or "auto" (gpt-image-1).
        n: Number of images to generate.

    Returns:
        The local file path(s) of the saved image(s).
    """ % IMAGE_MODEL
    try:
        import urllib.request

        client = _get_client()
        kwargs: dict = {"model": model or IMAGE_MODEL, "prompt": prompt, "n": n}
        if size and size != "auto":
            kwargs["size"] = size
        if quality and quality != "auto":
            kwargs["quality"] = quality
        result = client.images.generate(**kwargs)

        out_dir = _output_dir()
        saved: list[str] = []
        for i, item in enumerate(result.data):
            dest = out_dir / f"image-{_timestamp()}-{i}.png"
            if getattr(item, "b64_json", None):
                dest.write_bytes(base64.b64decode(item.b64_json))
            elif getattr(item, "url", None):
                with urllib.request.urlopen(item.url) as resp:  # noqa: S310
                    dest.write_bytes(resp.read())
            else:
                continue
            saved.append(str(dest))

        if not saved:
            return "Error: image API returned no image data."
        return "Saved image(s):\n" + "\n".join(saved)
    except Exception as exc:  # noqa: BLE001
        return f"Error generating image: {exc}"


@mcp.tool()
def transcribe_audio(
    audio_path: str,
    model: str | None = None,
    language: str | None = None,
    prompt: str | None = None,
) -> str:
    """Transcribe a local audio file to text (speech-to-text).

    Args:
        audio_path: Path to a local audio file (mp3, wav, m4a, webm, etc.).
        model: Transcription model. Defaults to OPENAI_TRANSCRIBE_MODEL (currently ``%s``).
        language: Optional ISO-639-1 code (e.g. "en") to improve accuracy.
        prompt: Optional hint with names/jargon to bias spelling.

    Returns:
        The transcribed text.
    """ % TRANSCRIBE_MODEL
    try:
        client = _get_client()
        path = Path(audio_path).expanduser()
        if not path.is_file():
            return f"Error: audio file not found: {audio_path}"
        kwargs: dict = {"model": model or TRANSCRIBE_MODEL}
        if language:
            kwargs["language"] = language
        if prompt:
            kwargs["prompt"] = prompt
        with path.open("rb") as fh:
            result = client.audio.transcriptions.create(file=fh, **kwargs)
        return getattr(result, "text", str(result))
    except Exception as exc:  # noqa: BLE001
        return f"Error transcribing audio: {exc}"


@mcp.tool()
def text_to_speech(
    text: str,
    voice: str = "alloy",
    model: str | None = None,
    response_format: Literal["mp3", "opus", "aac", "flac", "wav", "pcm"] = "mp3",
) -> str:
    """Synthesize speech from text and save it to the output directory.

    Args:
        text: The text to speak.
        voice: One of alloy, ash, ballad, coral, echo, fable, onyx, nova, sage, shimmer.
        model: TTS model. Defaults to OPENAI_TTS_MODEL (currently ``%s``).
        response_format: Audio container/codec for the saved file.

    Returns:
        The local file path of the saved audio.
    """ % TTS_MODEL
    try:
        client = _get_client()
        out_dir = _output_dir()
        dest = out_dir / f"speech-{_timestamp()}.{response_format}"
        response = client.audio.speech.create(
            model=model or TTS_MODEL,
            voice=voice,
            input=text,
            response_format=response_format,
        )
        response.write_to_file(dest)
        return f"Saved audio: {dest}"
    except Exception as exc:  # noqa: BLE001
        return f"Error generating speech: {exc}"


@mcp.tool()
def create_embedding(
    text: str,
    model: str | None = None,
    save_to_file: bool = False,
) -> str:
    """Create an embedding vector for a piece of text.

    Args:
        text: The text to embed.
        model: Embedding model. Defaults to OPENAI_EMBED_MODEL (currently ``%s``).
        save_to_file: If true, write the full vector to a JSON file and return the
            path instead of inlining all numbers.

    Returns:
        A summary (model, dimensions, value preview), or a saved file path.
    """ % EMBED_MODEL
    try:
        client = _get_client()
        used_model = model or EMBED_MODEL
        result = client.embeddings.create(model=used_model, input=text)
        vector = result.data[0].embedding
        if save_to_file:
            dest = _output_dir() / f"embedding-{_timestamp()}.json"
            dest.write_text(json.dumps({"model": used_model, "embedding": vector}))
            return f"Saved {len(vector)}-dim embedding ({used_model}) to {dest}"
        preview = ", ".join(f"{v:.4f}" for v in vector[:8])
        return (
            f"model: {used_model}\n"
            f"dimensions: {len(vector)}\n"
            f"first 8 values: [{preview}, ...]\n"
            f"(call with save_to_file=true to write the full vector)"
        )
    except Exception as exc:  # noqa: BLE001
        return f"Error creating embedding: {exc}"


@mcp.tool()
def moderate_content(text: str) -> str:
    """Check whether text violates OpenAI's usage policies (content moderation).

    Args:
        text: The text to evaluate.

    Returns:
        Whether the content was flagged and which categories tripped, with scores.
    """
    try:
        client = _get_client()
        result = client.moderations.create(model=MODERATION_MODEL, input=text)
        item = result.results[0]
        if not item.flagged:
            return "Not flagged. No policy categories were triggered."
        categories = item.categories.model_dump()
        scores = item.category_scores.model_dump()
        flagged = [name for name, hit in categories.items() if hit]
        lines = ["FLAGGED. Triggered categories:"]
        for name in flagged:
            lines.append(f"  - {name} (score {scores.get(name, 0):.3f})")
        return "\n".join(lines)
    except Exception as exc:  # noqa: BLE001
        return f"Error moderating content: {exc}"


@mcp.tool()
def list_models(name_contains: str | None = None) -> str:
    """List the OpenAI models available to this API key.

    Args:
        name_contains: Optional case-insensitive substring filter (e.g. "gpt", "tts").

    Returns:
        A newline-separated, sorted list of model IDs.
    """
    try:
        client = _get_client()
        models = sorted(m.id for m in client.models.list())
        if name_contains:
            needle = name_contains.lower()
            models = [m for m in models if needle in m.lower()]
        if not models:
            return "No models matched."
        return "\n".join(models)
    except Exception as exc:  # noqa: BLE001
        return f"Error listing models: {exc}"


def main() -> None:
    """Console-script entry point: run the server over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
