# mcp-openai

An MCP server that exposes OpenAI's most useful endpoints to Claude. The headline
tool is **image analysis** (vision → text via OpenAI's Responses API); it also wraps
text generation, image generation, transcription, text-to-speech, embeddings, content
moderation, and model listing.

## Tools

| Tool | What it does | Key inputs |
| --- | --- | --- |
| `analyze_image` | Vision/image analysis → text. Accepts a public URL, a `data:` URL, or a **local file path** (sent inline). | `image`, `prompt`, `detail` |
| `ask` | General text generation / Q&A. | `prompt`, `system` |
| `generate_image` | Text-to-image; saves PNG(s) to the output dir. | `prompt`, `size`, `quality`, `n` |
| `transcribe_audio` | Speech-to-text from a local audio file. | `audio_path`, `language` |
| `text_to_speech` | Text-to-speech; saves an audio file. | `text`, `voice`, `response_format` |
| `create_embedding` | Embedding vector for text. | `text`, `save_to_file` |
| `moderate_content` | Flags policy-violating content + categories. | `text` |
| `list_models` | Lists models available to your key. | `name_contains` |

Generated images/audio are written to `./outputs/` (override with `OPENAI_OUTPUT_DIR`).

## Setup

```bash
cd /Users/chrisvanek/Documents/GitHub/openai-mcp
cp .env.example .env   # then put your real key in .env
uv sync
```

Your `OPENAI_API_KEY` lives in `.env` (gitignored). Optional model overrides are
documented in `.env.example`.

### Quick check

```bash
# List the models your key can see (smoke test)
uv run python -c "from mcp_openai.server import list_models; print(list_models('gpt'))"
```

## Register with Claude

### Claude Code

```bash
claude mcp add openai -- uv run --directory /Users/chrisvanek/Documents/GitHub/openai-mcp mcp-openai
```

Or add to a project-local `.mcp.json`:

```json
{
  "mcpServers": {
    "openai": {
      "command": "uv",
      "args": ["run", "--directory", "/Users/chrisvanek/Documents/GitHub/openai-mcp", "mcp-openai"]
    }
  }
}
```

### Claude Desktop

Edit `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "openai": {
      "command": "uv",
      "args": ["run", "--directory", "/Users/chrisvanek/Documents/GitHub/openai-mcp", "mcp-openai"]
    }
  }
}
```

The server reads `OPENAI_API_KEY` from the `.env` file in this directory, so you don't
need to put the key in the client config. (If you prefer, you can instead add an
`"env": { "OPENAI_API_KEY": "sk-..." }` block to the config above.)

Restart Claude Desktop / reload Claude Code after editing the config.

## Configuration (env)

| Variable | Default | Purpose |
| --- | --- | --- |
| `OPENAI_API_KEY` | — | **Required.** Your OpenAI key. |
| `OPENAI_VISION_MODEL` | `gpt-5.5` | Model for `analyze_image`. |
| `OPENAI_TEXT_MODEL` | `gpt-5.5` | Model for `ask`. |
| `OPENAI_IMAGE_MODEL` | `gpt-image-2` | Model for `generate_image`. |
| `OPENAI_TRANSCRIBE_MODEL` | `gpt-4o-transcribe` | Model for `transcribe_audio`. |
| `OPENAI_TTS_MODEL` | `gpt-4o-mini-tts` | Model for `text_to_speech`. |
| `OPENAI_EMBED_MODEL` | `text-embedding-3-small` | Model for `create_embedding`. |
| `OPENAI_MODERATION_MODEL` | `omni-moderation-latest` | Model for `moderate_content`. |
| `OPENAI_BASE_URL` | OpenAI default | Override for Azure/OpenAI-compatible proxies. |
| `OPENAI_OUTPUT_DIR` | `outputs` | Where generated images/audio are saved. |

## Security

Keep your API key in `.env` (gitignored) and **rotate any key that has been shared in
plaintext**. Never commit `.env`.
