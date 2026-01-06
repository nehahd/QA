from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from contextlib import asynccontextmanager
from pathlib import Path
import textwrap
import os
import requests
import torch

# LangChain
from langchain_community.document_loaders import PyPDFLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
from langchain.schema import Document

# Hugging Face
from huggingface_hub import hf_hub_url

# LLaMA CPP
from llama_cpp import Llama

# ---------------------------------------------------
# Paths & Config
# ---------------------------------------------------
BASE_DIR = Path(__file__).parent

PDF_FOLDER = BASE_DIR / "data"
VECTORSTORE_PATH = BASE_DIR / "vectorstore"
MODELS_DIR = BASE_DIR / "models"

LLAMA_MODEL_NAME = "llama-3-8b-instruct.Q4_K_M.gguf"
LLAMA_MODEL_PATH = MODELS_DIR / LLAMA_MODEL_NAME
HF_REPO_ID = "TheBloke/Llama-3-8B-Instruct-GGUF"

EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

#LLAMA_MAX_TOKENS = 1000
LLAMA_MAX_TOKENS = 256
#LLAMA_TEMPERATURE = 0.0
LLAMA_TEMPERATURE = 0.3
N_THREADS = min(8, os.cpu_count() or 1)

vectorstore = None
embeddings = None
llm = None

# ---------------------------------------------------
# Device Detection
# ---------------------------------------------------
USE_GPU = torch.cuda.is_available()
DEVICE = "cuda" if USE_GPU else "cpu"

print(f"🖥 Device detected: {DEVICE.upper()}")

# ---------------------------------------------------
# Model download
# ---------------------------------------------------
def ensure_llama_model():
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    if LLAMA_MODEL_PATH.exists():
        print("✔ LLaMA model already exists")
        return

    hf_token = os.getenv("HF_TOKEN")
    if not hf_token:
        raise RuntimeError(
            "❌ HF_TOKEN not found.\n"
            "Set it before running:\n"
            "Windows: setx HF_TOKEN hf_xxx\n"
            "Linux/macOS: export HF_TOKEN=hf_xxx"
        )

    print("⬇️ Downloading LLaMA model from Hugging Face...")

    url = hf_hub_url(
        repo_id=HF_REPO_ID,
        filename=LLAMA_MODEL_NAME
    )

    headers = {"Authorization": f"Bearer {hf_token}"}

    with requests.get(url, headers=headers, stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(LLAMA_MODEL_PATH, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)

    print("✅ Model download completed")

# ---------------------------------------------------
# App Lifecycle
# ---------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    global vectorstore, embeddings, llm

    print("🚀 Starting IPR PDF Chatbot")

    # 1️⃣ Ensure model
    ensure_llama_model()

    # 2️⃣ Embeddings (CPU/GPU auto)
    embeddings = HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL_NAME,
        model_kwargs={"device": DEVICE}
    )

    # 3️⃣ FAISS
    if VECTORSTORE_PATH.exists():
        print("📦 Loading FAISS index")
        vectorstore = FAISS.load_local(
            str(VECTORSTORE_PATH),
            embeddings,
            allow_dangerous_deserialization=True
        )
    else:
        print("📚 Building FAISS index")
        docs = []

        for pdf in PDF_FOLDER.glob("*.pdf"):
            loader = PyPDFLoader(str(pdf))
            docs.extend(loader.load())
            print(f"✔ Loaded {pdf.name}")

        if not docs:
            raise RuntimeError("❌ No PDFs found in data/")

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=500,
            chunk_overlap=100
        )

        chunks = splitter.split_documents(docs)
        vectorstore = FAISS.from_documents(chunks, embeddings)
        vectorstore.save_local(str(VECTORSTORE_PATH))

    # 4️⃣ Load LLaMA (CPU / GPU)
    llama_args = {
        "model_path": str(LLAMA_MODEL_PATH),
        "n_threads": N_THREADS,
        "n_ctx": 1024,
        "n_batch": 512,
        "use_mmap": True,
        "use_mlock": True,
    }

    if USE_GPU:
        llama_args["n_gpu_layers"] = -1  # use all layers on GPU
        llama_args["n_batch"] = 1024
        print("🚀 LLaMA running on GPU")
    else:
        print("🐢 LLaMA running on CPU")

    llm = Llama(**llama_args)

    print("✅ Chatbot ready")
    yield

# ---------------------------------------------------
# FastAPI App
# ---------------------------------------------------
app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
def home():
    return {"status": "running", "device": DEVICE}

@app.get("/gui")
def gui():
    return FileResponse("static/index.html")

# ---------------------------------------------------
# API Models
# ---------------------------------------------------
class QuestionRequest(BaseModel):
    question: str

class AnswerResponse(BaseModel):
    question: str
    answer: str

# ---------------------------------------------------
# Helpers
# ---------------------------------------------------
def build_context_from_docs(docs: list[Document], max_chars: int = 2000) -> str:
    parts, total = [], 0
    for d in docs:
        text = d.page_content.strip()
        if not text:
            continue
        if total + len(text) > max_chars:
            break
        parts.append(text)
        total += len(text)
    return "\n---\n".join(parts)

def clean_incomplete_sentence(text: str) -> str:
    if not text:
        return ""

    text = text.strip()
    endings = [".", "?", "!"]

    last_end = max(text.rfind(e) for e in endings)
    return text if last_end == -1 else text[: last_end + 1]

# ---------------------------------------------------
# Chat Endpoint (STRICT PDF ONLY)
# ---------------------------------------------------
@app.post("/chat/", response_model=AnswerResponse)
async def chat(req: QuestionRequest):
    q = req.question.strip()
    print(f"Question : {q}")
    retriever = vectorstore.as_retriever(search_kwargs={"k": 2})
    docs = retriever.invoke(q)

    if not docs:
        return AnswerResponse(question=q, answer="Information not found in context.")

    context = build_context_from_docs(docs, max_chars=1200)

    # System message sets the "No Filler" rule
    system_message = "You are a precise assistant. You are intelligent you can go through docs, retriever. Provide answers strictly from context. Never use phrases like 'According to the context' or 'The answer is'."

    # Prompt with examples of both short and long answers
    prompt = textwrap.dedent(f"""
        Rules:
        1. Give the full information present in the context. If the context has n nomber of sentences about the topic, provide all those n.
        2. If the answer is a single word or name, provide just that word.
        3. Greet back if the user greets you.

        
        Current Context:
        {context}

        Question: {q}
        Answer:
    """).strip()

    response = llm.create_chat_completion(
        messages=[
            {"role": "system", "content": system_message},
            {"role": "user", "content": prompt}
        ],
        max_tokens=LLAMA_MAX_TOKENS,
        temperature=LLAMA_TEMPERATURE,
        # Stop sequence prevents the model from generating its own next questions
        stop=["Question:", "Context:", "Example:"] 
    )

    raw_answer = response["choices"][0]["message"]["content"].strip()
    
    # Post-processing cleanup to ensure no "The answer is:" remains
    prefixes_to_remove = ["answer:", "the answer is:", "according to the context,", "according to the text,"]
    clean_answer = raw_answer
    for prefix in prefixes_to_remove:
        if clean_answer.lower().startswith(prefix):
            clean_answer = clean_answer[len(prefix):].strip()

    # Use the existing cleaning function for incomplete sentences
    final_answer = clean_incomplete_sentence(clean_answer)

    print(f"💬 Final Answer: {final_answer}")
    return AnswerResponse(question=q, answer=final_answer)