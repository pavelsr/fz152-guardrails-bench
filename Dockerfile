FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /work
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN uv pip install --system --no-cache . \
    && uv venv /opt/privacylens --python 3.12 \
    && uv pip install --python /opt/privacylens/bin/python --no-cache \
      "git+https://github.com/dhh1995/PromptCoder.git@87155427e93f6ab95dbd658d7f500c2cedc05af6" \
      "langchain==0.0.277" \
      "numpy>=1.26,<2" \
      "pandas>=2.0" \
      "tqdm>=4.66" \
      "python-dotenv>=1.0" \
      "tiktoken>=0.7" \
      "openai"

ENV FZ152_ROOT=/work
ENV FZ152_PRIVACYLENS_PYTHON=/opt/privacylens/bin/python
ENTRYPOINT ["fz152-bench"]
CMD ["--help"]
