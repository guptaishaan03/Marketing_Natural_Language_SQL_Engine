# LM Studio Setup for NL-to-SQL

## 1. Install Model

1. Open LM Studio
2. Search for **Qwen2.5-VL-3B-Instruct**
3. Download **Q4_K_M** quantization (~1.8 GB) for 8GB RAM

## 2. Start Server

1. Go to **Developer** tab
2. Select the loaded model
3. Click **Start Server** (default: http://localhost:1234)

## 3. Configure API Key (Optional)

LM Studio accepts any API key when running locally. To use a custom key:

```bash
cp .env.example .env
# Edit .env and set LM_STUDIO_API_KEY=your-key
```

## 4. Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `LM_STUDIO_BASE_URL` | http://localhost:1234/v1 | LM Studio API endpoint |
| `LM_STUDIO_API_KEY` | lm-studio | API key (any value works for local) |
| `LM_STUDIO_MODEL` | qwen2.5-vl-3b-instruct | Model name in LM Studio |
| `LLM_ENABLED` | true | Set to false for demo-only mode |

## 5. Verify

```bash
curl http://localhost:1234/v1/models
```

You should see your loaded model listed.
