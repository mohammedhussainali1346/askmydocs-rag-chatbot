import hashlib
import io
import os
import re
import tempfile
import zipfile
from pathlib import Path

import chromadb
import pytesseract
import streamlit as st
from dotenv import load_dotenv
from groq import Groq
from langchain_community.document_loaders import Docx2txtLoader, PyPDFLoader, TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pdf2image import convert_from_path
from sentence_transformers import SentenceTransformer

# ==========================================
# PROJECT SETTINGS
# ==========================================

PROJECT_FOLDER = Path(__file__).parent
# The app uses its own local database because it indexes session uploads,
# while the notebook indexes the fixed documents/ folder for development tests.
DATABASE_FOLDER = PROJECT_FOLDER / "chroma_db_app"

CHUNK_SIZE = 350
CHUNK_OVERLAP = 50
TOP_K = 3
# 1.4 includes the verified billing-contact chunk while unrelated test questions
# remain much farther away. Keep this aligned with the notebook.
DISTANCE_THRESHOLD = 1.4
OCR_LANGUAGE = "eng"

load_dotenv(PROJECT_FOLDER / ".env")


# ==========================================
# DOCUMENT LOADING
# ==========================================


def clean_text(text):
    text = re.sub(r"[ \t]+", " ", text.strip())
    return re.sub(r"\n{3,}", "\n\n", text)


def get_section_name(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[0][:80] if lines else "Unlabelled section"


def add_metadata(documents, source_name, document_type, extraction_method):
    for document in documents:
        document.metadata["source"] = source_name
        document.metadata["document_type"] = document_type
        document.metadata["extraction_method"] = extraction_method
    return documents


# Step 1: Read a scanned PDF page with Tesseract OCR
def ocr_pdf_page(pdf_path, page_number):
    image = convert_from_path(
        pdf_path,
        dpi=300,
        first_page=page_number + 1,
        last_page=page_number + 1,
    )[0]
    return pytesseract.image_to_string(image, lang=OCR_LANGUAGE).strip()


# Step 2: Load normal PDF text and use OCR only for image-only pages
def load_pdf_with_ocr_fallback(file_path, source_name):
    pages = PyPDFLoader(str(file_path)).load()

    for page in pages:
        page_number = page.metadata.get("page", 0)
        extracted_text = page.page_content.strip()

        if len(extracted_text) < 20:
            extracted_text = ocr_pdf_page(file_path, page_number)
            page.metadata["extraction_method"] = "tesseract_ocr"
        else:
            page.metadata["extraction_method"] = "pypdf"

        page.page_content = extracted_text
        page.metadata["source"] = source_name
        page.metadata["document_type"] = "pdf"

    return pages


# Step 3: Load one supported file and keep its source metadata
def load_file(file_path, source_name):
    extension = file_path.suffix.lower()

    if extension == ".pdf":
        documents = load_pdf_with_ocr_fallback(file_path, source_name)
    elif extension == ".docx":
        documents = add_metadata(
            Docx2txtLoader(str(file_path)).load(), source_name, "docx", "docx2txt"
        )
    elif extension == ".txt":
        documents = add_metadata(
            TextLoader(
                str(file_path), encoding="utf-8", autodetect_encoding=True
            ).load(),
            source_name,
            "txt",
            "text_loader",
        )
    else:
        return []

    for document in documents:
        document.page_content = clean_text(document.page_content)

    return documents


def load_uploaded_documents(uploaded_files):
    uploaded_documents = []
    skipped_files = []

    with tempfile.TemporaryDirectory() as temporary_folder:
        temporary_folder = Path(temporary_folder)

        for number, (file_name, file_data) in enumerate(uploaded_files, start=1):
            safe_name = Path(file_name).name
            temporary_path = temporary_folder / f"{number}_{safe_name}"
            temporary_path.write_bytes(file_data)
            source_name = f"Uploaded: {Path(file_name).as_posix()}"

            try:
                uploaded_documents.extend(load_file(temporary_path, source_name))
            except Exception as error:
                skipped_files.append(f"{file_name} ({error})")

    return uploaded_documents, skipped_files


def load_zip_documents(uploaded_archives):
    uploaded_documents = []
    skipped_files = []

    with tempfile.TemporaryDirectory() as temporary_folder:
        temporary_folder = Path(temporary_folder)

        for archive_number, (archive_name, archive_data) in enumerate(
            uploaded_archives, start=1
        ):
            try:
                with zipfile.ZipFile(io.BytesIO(archive_data)) as archive:
                    for file_number, member in enumerate(archive.infolist(), start=1):
                        member_path = Path(member.filename)
                        if member.is_dir() or member_path.suffix.lower() not in {
                            ".pdf",
                            ".docx",
                            ".txt",
                        }:
                            continue

                        safe_name = member_path.name
                        temporary_path = (
                            temporary_folder
                            / f"{archive_number}_{file_number}_{safe_name}"
                        )
                        temporary_path.write_bytes(archive.read(member))
                        source_name = f"Uploaded: {archive_name} / {member.filename}"

                        try:
                            uploaded_documents.extend(
                                load_file(temporary_path, source_name)
                            )
                        except Exception as error:
                            skipped_files.append(f"{member.filename} ({error})")
            except zipfile.BadZipFile:
                skipped_files.append(f"{archive_name} (not a valid ZIP archive)")

    return uploaded_documents, skipped_files


# ==========================================
# EMBEDDINGS AND VECTOR DATABASE
# ==========================================


@st.cache_resource
def get_embedding_model():
    return SentenceTransformer("all-MiniLM-L6-v2")


@st.cache_resource(show_spinner=False)
def build_collection(uploaded_files=(), uploaded_archives=()):
    # Step 1: Load the selected documents
    documents = []
    skipped_files = []

    file_documents, file_errors = load_uploaded_documents(uploaded_files)
    zip_documents, zip_errors = load_zip_documents(uploaded_archives)

    documents.extend(file_documents)
    documents.extend(zip_documents)
    skipped_files.extend(file_errors)
    skipped_files.extend(zip_errors)

    if not documents:
        raise ValueError(
            "Choose PDF, DOCX, TXT files, a folder, or a ZIP archive containing those file types."
        )

    # Step 2: Split the document text into searchable chunks
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
    )
    chunks = text_splitter.split_documents(documents)

    for number, chunk in enumerate(chunks, start=1):
        chunk.metadata["chunk_index"] = number
        chunk.metadata["section"] = get_section_name(chunk.page_content)

    # Step 3: Create simple lists for ChromaDB
    chunk_texts = []
    chunk_metadatas = []
    chunk_ids = []

    for chunk in chunks:
        chunk_texts.append(chunk.page_content)
        chunk_metadatas.append(dict(chunk.metadata))
        unique_text = (
            f"{chunk.metadata['source']}:"
            f"{chunk.metadata['chunk_index']}:"
            f"{chunk.page_content}"
        )
        chunk_ids.append(hashlib.sha256(unique_text.encode("utf-8")).hexdigest())

    # Step 4: Generate embeddings for every chunk
    embedding_model = get_embedding_model()
    chunk_embeddings = embedding_model.encode(chunk_texts).tolist()

    # Step 5: Replace the previous selected knowledge base without duplicates
    chroma_client = chromadb.PersistentClient(path=str(DATABASE_FOLDER))
    collection = chroma_client.get_or_create_collection("company_faq_chatbot")

    old_ids = collection.get()["ids"]
    if old_ids:
        collection.delete(ids=old_ids)

    collection.upsert(
        ids=chunk_ids,
        documents=chunk_texts,
        metadatas=chunk_metadatas,
        embeddings=chunk_embeddings,
    )

    document_count = len({document.metadata["source"] for document in documents})
    return collection, document_count, skipped_files


def clear_selected_collection():
    """Remove the current selected knowledge base from the local database."""
    chroma_client = chromadb.PersistentClient(path=str(DATABASE_FOLDER))
    collection = chroma_client.get_or_create_collection("company_faq_chatbot")
    existing_ids = collection.get()["ids"]

    if existing_ids:
        collection.delete(ids=existing_ids)


# ==========================================
# RETRIEVAL AND ANSWERING
# ==========================================


def format_source(metadata):
    page = metadata.get("page_label")

    if page is None and metadata.get("page") is not None:
        page = int(metadata["page"]) + 1

    location = (
        f"Page {page}"
        if page is not None
        else metadata.get("section", "Unlabelled section")
    )
    return f"{metadata.get('source', 'Unknown source')} - {location} - Chunk {metadata.get('chunk_index', '?')}"


def retrieve(question, collection, top_k=TOP_K):
    # Step 1: Stop safely when no chunks have been indexed
    if collection.count() == 0:
        return [], []

    # Step 2: Convert the question into an embedding vector
    embedding_model = get_embedding_model()
    question_embedding = embedding_model.encode([question]).tolist()

    # Step 3: Search the most similar chunks
    results = collection.query(
        query_embeddings=question_embedding,
        n_results=min(top_k, collection.count()),
        include=["documents", "metadatas", "distances"],
    )

    # Step 4: Keep only chunks that pass the relevance check
    relevant_documents = []
    relevant_metadatas = []

    for document, metadata, distance in zip(
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0],
    ):
        if distance <= DISTANCE_THRESHOLD:
            relevant_documents.append(document)
            relevant_metadatas.append(metadata)

    return relevant_documents, relevant_metadatas


def answer_index_overview(question, collection):
    """Answer the three document-overview questions directly from indexed data."""
    # Accept normal punctuation and wording variations from the suggested prompts.
    normalised_question = re.sub(r"[^a-z0-9 ]", " ", question.lower())
    normalised_question = " ".join(normalised_question.split())

    asks_for_documents = (
        "what documents" in normalised_question
        or "documents available" in normalised_question
        or "list documents" in normalised_question
    )
    asks_for_topics = (
        "topics covered" in normalised_question
        or "list topics" in normalised_question
        or "what topics" in normalised_question
    )
    asks_for_summaries = (
        "summarize" in normalised_question or "summarise" in normalised_question
    ) and ("document" in normalised_question or "each" in normalised_question)

    if not (asks_for_documents or asks_for_topics or asks_for_summaries):
        return None

    indexed_data = collection.get(include=["documents", "metadatas"])
    indexed_documents = indexed_data["documents"]
    indexed_metadatas = indexed_data["metadatas"]

    if not indexed_documents:
        return "Answer: I don't know.\nSource: None", []

    document_details = {}

    for document, metadata in zip(indexed_documents, indexed_metadatas):
        source_name = metadata.get("source", "Unknown source")

        if source_name not in document_details:
            document_details[source_name] = {
                "metadata": metadata,
                "sections": [],
                "preview": document,
            }

        section = metadata.get("section", "Unlabelled section")
        if section not in document_details[source_name]["sections"]:
            document_details[source_name]["sections"].append(section)

    sources = []
    for detail in document_details.values():
        sources.append(format_source(detail["metadata"]))

    # Step 1: List the actual indexed document names.
    if asks_for_documents:
        answer_lines = ["Answer: The indexed documents are:"]
        for source_name in document_details:
            answer_lines.append(f"- {source_name}")
        return "\n".join(answer_lines), sources

    # Step 2: List section headings found in the indexed content.
    if asks_for_topics:
        answer_lines = ["Answer: The indexed documents cover these topics:"]
        for source_name, detail in document_details.items():
            topics = "; ".join(detail["sections"][:3])
            answer_lines.append(f"- {source_name}: {topics}")
        return "\n".join(answer_lines), sources

    # Step 3: Show a source-grounded preview for every indexed document.
    answer_lines = ["Answer: Here is a short preview of each indexed document:"]
    for source_name, detail in document_details.items():
        preview = " ".join(detail["preview"].split())[:280]
        answer_lines.append(f"- {source_name}: {preview}")
    return "\n".join(answer_lines), sources


def get_document_suggestions(collection, questions_per_document=1):
    """Create one beginner-friendly question from every indexed document."""
    indexed_data = collection.get(include=["metadatas"])
    document_sections = {}

    for metadata in indexed_data["metadatas"]:
        source_name = metadata.get("source", "document")
        section_name = metadata.get("section", "")

        if not section_name or section_name == "Unlabelled section":
            continue

        if source_name not in document_sections:
            document_sections[source_name] = []

        if section_name in document_sections[source_name]:
            continue

        document_sections[source_name].append(section_name)

    suggestions = []

    for source_name, sections in document_sections.items():
        document_questions = []

        # Use a real heading from this document.
        for section_name in sections:
            document_questions.append(
                f"What does {source_name} say about {section_name}?"
            )

            if len(document_questions) == questions_per_document:
                break

        # Add a useful document-level question if there is no usable heading.
        if len(document_questions) < questions_per_document:
            document_questions.append(f"What are the main points in {source_name}?")

        suggestions.extend(document_questions[:questions_per_document])

    # Include files with no detectable headings.
    for metadata in indexed_data["metadatas"]:
        source_name = metadata.get("source", "document")

        if source_name in document_sections:
            continue

        suggestions.append(f"What are the main points in {source_name}?")
        document_sections[source_name] = []

    return suggestions


def choose_suggested_question(question):
    """Send a clicked suggestion to the chat on the next app redraw."""
    st.session_state.pending_question = question


def answer_small_talk(question):
    """Handle simple greetings and help requests without searching documents."""
    normalised_question = re.sub(r"[^a-z0-9 ]", " ", question.lower())
    normalised_question = " ".join(normalised_question.split())

    greetings = ["hi", "hello", "hey", "good morning", "good afternoon", "good evening"]
    help_requests = ["help", "what can you do", "how does this work"]
    thanks = ["thanks", "thank you"]

    if normalised_question in greetings or normalised_question.startswith(
        ("hi ", "hello ", "hey ")
    ):
        return (
            "Hello! I can answer questions from your indexed documents, "
            "list the available files, summarize them, or help you find "
            "which document covers a topic.",
            [],
        )

    if normalised_question in help_requests:
        return (
            "You can ask a question about the uploaded documents, such as "
            "'Which file discusses remote work?' or 'Where can I find customer support information?'",
            [],
        )

    if normalised_question in thanks:
        return "You're welcome! Ask me anything about your indexed documents.", []

    return None


def answer_document_location(question, collection):
    """Point users to the indexed file and section most relevant to a topic."""
    normalised_question = re.sub(r"[^a-z0-9 ]", " ", question.lower())
    normalised_question = " ".join(normalised_question.split())

    location_phrases = [
        "where can i find",
        "where can i look",
        "where i can find",
        "where i can look",
        "where should i look",
        "which file",
        "which document",
        "where is",
        "find information about",
    ]

    matched_phrase = ""
    for phrase in location_phrases:
        if phrase in normalised_question:
            matched_phrase = phrase
            break

    if not matched_phrase:
        return None

    topic = normalised_question.replace(matched_phrase, "").strip()
    topic = re.sub(r"^(for|about|on|this|the) ", "", topic).strip()
    topic = topic.replace("topic", "").replace("thing", "").strip()

    if not topic:
        return (
            "Please tell me the topic you want to find. For example: "
            "'Which file discusses remote work?'",
            [],
        )

    documents, metadatas = retrieve(topic, collection)
    if not documents:
        return "Answer: I don't know.\nSource: None", []

    sources = []
    for metadata in metadatas:
        source = format_source(metadata)
        if source not in sources:
            sources.append(source)

    answer_lines = [f"Answer: You can find information about {topic} in:"]
    for source in sources:
        answer_lines.append(f"- {source}")

    return "\n".join(answer_lines), sources


def answer_question(question, collection):
    small_talk_answer = answer_small_talk(question)
    if small_talk_answer is not None:
        return small_talk_answer

    overview_answer = answer_index_overview(question, collection)
    if overview_answer is not None:
        return overview_answer

    location_answer = answer_document_location(question, collection)
    if location_answer is not None:
        return location_answer

    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise ValueError(
            "GROQ_API_KEY is missing. Add it to the .env file beside app.py."
        )

    documents, metadatas = retrieve(question, collection)
    if not documents:
        return "Answer: I don't know.\nSource: None", []

    source_map = {}
    context_parts = []

    for number, (document, metadata) in enumerate(zip(documents, metadatas), start=1):
        source_map[str(number)] = format_source(metadata)
        context_parts.append(
            f"[{number}]\nSource: {source_map[str(number)]}\nContent:\n{document}"
        )

    context = "\n\n".join(context_parts)

    system_prompt = """
You are a helpful company FAQ assistant.

Answer only using the provided context. Do not use outside knowledge, make
assumptions, or invent company information.

If the context does not contain the answer, respond exactly:
Answer: I don't know.
Source: None

If the answer is available, respond with a short answer and a Source line
containing only supporting source IDs, for example: Source: [1] or Source: [1], [2].
Never invent a source ID.
"""

    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"},
        ],
        temperature=0,
    )

    answer = response.choices[0].message.content.strip()

    if "i don't know" in answer.lower():
        return "Answer: I don't know.\nSource: None", []

    source_line = ""
    for line in answer.splitlines():
        if line.strip().lower().startswith("source:"):
            source_line = line
            break

    # Groq may place valid IDs inline instead of on a separate Source line.
    citation_text = source_line if source_line else answer
    # Groq may use normal [1] or full-width 【1】 brackets for citations.
    citation_ids = re.findall(r"[\[【](\d+)[\]】]", citation_text)
    sources = []

    # Reject an answer when its citation is missing or does not match retrieval.
    if not citation_ids or any(
        citation_id not in source_map for citation_id in citation_ids
    ):
        return "Answer: I don't know.\nSource: None", []

    for citation_id in citation_ids:
        source = source_map[citation_id]
        if source not in sources:
            sources.append(source)

    answer_lines = []
    for line in answer.splitlines():
        if "source:" not in line.lower():
            answer_lines.append(line)

    answer_text = "\n".join(answer_lines).replace("Answer:", "").strip()

    if not answer_text:
        return "Answer: I don't know.\nSource: None", []

    return f"Answer: {answer_text}", sources


# ==========================================
# STREAMLIT INTERFACE
# ==========================================

st.set_page_config(page_title="AskMyDocs", page_icon="📚", layout="wide")

st.markdown(
    """
    <style>
        .stApp {background: #171716; color: #f5f3f0;}
        .block-container {max-width: 1120px; padding-top: 5.5rem;}
        section[data-testid="stSidebar"] {background: #20201e; border-right: 1px solid #41403d;}
        section[data-testid="stSidebar"] > div {padding-top: 3.5rem;}
        section[data-testid="stSidebar"] h1,
        section[data-testid="stSidebar"] h2,
        section[data-testid="stSidebar"] h3,
        section[data-testid="stSidebar"] p,
        section[data-testid="stSidebar"] label,
        section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] {color: #f2f0ed !important;}
        section[data-testid="stSidebar"] div.stButton > button {
            background: #302f2c;
            border: 1px solid #5a5853;
            color: #f5f3f0;
        }
        section[data-testid="stSidebar"] div.stButton > button[kind="primary"] {
            background: #de4d5d;
            border-color: #de4d5d;
            color: #ffffff;
        }
        section[data-testid="stSidebar"] div.stButton > button:disabled {
            background: #393834;
            color: #908f8b;
        }
        section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] {
            background: #302f2c !important;
            border: 1px solid #5a5853;
        }
        section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] *,
        section[data-testid="stSidebar"] [data-testid="stFileUploaderFileName"],
        section[data-testid="stSidebar"] [data-testid="stFileUploaderFileData"] {color: #f5f3f0 !important;}
        section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] button {
            background: #45433f !important;
            border: 1px solid #6a6862 !important;
        }
        section[data-testid="stSidebar"] [data-testid="stFileUploaderFile"] {background: #292825 !important;}
        .selected-file {color: #f5f3f0; font-size: 0.88rem; margin: 0.3rem 0;}
        h1 {font-size: 2.45rem !important; letter-spacing: -0.03em; margin-bottom: 0.15rem !important;}
        div.stButton > button {border-radius: 9px; min-height: 2.55rem; font-weight: 600;}
        div[data-testid="stFileUploaderDropzone"] {border-radius: 10px;}
        div[data-testid="stFileUploaderDropzone"] button {border-radius: 8px;}
        div[data-testid="stChatInput"] {max-width: 680px; margin: 2rem auto 0 auto;}
        div[data-testid="stChatInput"] textarea {border-radius: 10px;}
        .intro {color: #aaa8a3; font-size: 1rem; margin-bottom: 1rem;}
        .suggestions {color: #aaa8a3; font-size: 0.9rem; margin-bottom: 2rem;}
        .status {max-width: 680px; margin: 0 auto 1rem auto; color: #74d9b4;}
        div[data-testid="stDataFrame"] {max-width: 930px; margin: 0 auto 1.5rem auto;}
    </style>
    """,
    unsafe_allow_html=True,
)

if "messages" not in st.session_state:
    st.session_state.messages = []

if "active_uploads" not in st.session_state:
    st.session_state.active_uploads = ()

if "active_archives" not in st.session_state:
    st.session_state.active_archives = ()

if "active_upload_names" not in st.session_state:
    st.session_state.active_upload_names = []

if "indexing_requested" not in st.session_state:
    st.session_state.indexing_requested = False


def clear_chat_history():
    """Clear messages before Streamlit redraws the page."""
    st.session_state.messages = []


def get_file_icon(file_name):
    """Return an easy-to-see icon for each supported document type."""
    extension = Path(file_name).suffix.lower()

    if extension == ".pdf":
        return "📕"
    if extension == ".docx":
        return "📘"
    if extension == ".txt":
        return "📄"
    if extension == ".zip":
        return "🗜️"
    return "📁"


with st.sidebar:
    st.header("Add documents")
    st.caption("Choose the documents this chat should search.")
    st.markdown("**Upload type**")
    upload_type = st.radio(
        "Upload type", ["Files", "Folder", "ZIP archive"], label_visibility="collapsed"
    )
    pending_uploads = ()
    pending_archives = ()

    if upload_type == "Files":
        uploaded_files = st.file_uploader(
            "Choose one or more files",
            type=["pdf", "docx", "txt"],
            accept_multiple_files=True,
            key="pending_files",
        )
        pending_uploads = tuple(
            (uploaded_file.name, uploaded_file.getvalue())
            for uploaded_file in uploaded_files
        )
    elif upload_type == "Folder":
        st.caption(
            "Choose one folder. All supported files in it and its subfolders are added."
        )
        folder_files = st.file_uploader(
            "Choose a folder",
            type=["pdf", "docx", "txt"],
            accept_multiple_files="directory",
            key="pending_folder_files",
        )
        pending_uploads = tuple(
            (uploaded_file.name, uploaded_file.getvalue())
            for uploaded_file in folder_files
        )
    else:
        uploaded_archives = st.file_uploader(
            "Choose a ZIP archive",
            type=["zip"],
            accept_multiple_files=True,
            key="pending_archives",
        )
        pending_archives = tuple(
            (uploaded_archive.name, uploaded_archive.getvalue())
            for uploaded_archive in uploaded_archives
        )

    has_pending_uploads = bool(pending_uploads or pending_archives)
    pending_names = [name for name, _ in pending_uploads + pending_archives]

    if pending_names:
        st.markdown("**Selected files**")
        for file_name in pending_names:
            st.markdown(
                f"<div class='selected-file'>{get_file_icon(file_name)} {file_name}</div>",
                unsafe_allow_html=True,
            )

    if st.button(
        "Process and index",
        type="primary",
        use_container_width=True,
        disabled=not has_pending_uploads,
    ):
        build_collection.clear()
        st.session_state.active_uploads = pending_uploads
        st.session_state.active_archives = pending_archives
        st.session_state.active_upload_names = [
            name for name, _ in pending_uploads + pending_archives
        ]
        st.session_state.messages = []
        st.session_state.indexing_requested = True
        st.rerun()

    if st.session_state.active_upload_names:
        st.success(f"Indexed: {', '.join(st.session_state.active_upload_names)}")
        if st.button("Remove indexed documents", use_container_width=True):
            clear_selected_collection()
            build_collection.clear()
            st.session_state.active_uploads = ()
            st.session_state.active_archives = ()
            st.session_state.active_upload_names = []
            st.session_state.messages = []
            st.session_state.indexing_requested = False
            st.rerun()

    st.divider()
    st.button(
        "Clear chat history",
        use_container_width=True,
        on_click=clear_chat_history,
    )

st.markdown("<div style='text-align: center;'>", unsafe_allow_html=True)
st.title("📚 AskMyDocs")
st.markdown(
    "<p class='intro'>Upload documents, index them, and ask questions using RAG.</p>",
    unsafe_allow_html=True,
)
st.markdown(
    "<p class='suggestions'>Index your documents to see starter questions and document-specific suggestions.</p>",
    unsafe_allow_html=True,
)
st.markdown("</div>", unsafe_allow_html=True)

if not (st.session_state.active_uploads or st.session_state.active_archives):
    st.info(
        "Choose files, one folder, or a ZIP archive in the sidebar, then select Process and index."
    )
    st.stop()

try:
    progress_bar = None
    progress_message = None

    if st.session_state.indexing_requested:
        progress_message = st.sidebar.empty()
        progress_message.info("Indexing your documents...")
        progress_bar = st.sidebar.progress(15, text="Preparing documents")
        progress_bar.progress(35, text="Reading and splitting documents")

    collection, document_count, skipped_files = build_collection(
        st.session_state.active_uploads, st.session_state.active_archives
    )

    if progress_bar:
        progress_bar.progress(100, text="Indexing complete")
        progress_message.success("Documents indexed successfully.")
        st.session_state.indexing_requested = False

    st.subheader("Latest upload results")
    upload_results = []

    for file_name in st.session_state.active_upload_names:
        upload_results.append(
            {
                "file_name": file_name,
                "status": "Indexed successfully",
            }
        )

    st.dataframe(upload_results, use_container_width=True, hide_index=True)
    st.markdown(
        f"<div class='status'>{document_count} documents and {collection.count()} chunks are ready to search.</div>",
        unsafe_allow_html=True,
    )
    if skipped_files:
        st.warning("Some files could not be indexed: " + "; ".join(skipped_files))
except Exception as error:
    st.error(f"Could not prepare the document index: {error}")
    st.stop()

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message.get("sources"):
            st.caption("Sources")
            for source in message["sources"]:
                st.caption(f"- {source}")

# Keep starter questions visible after every chat response.
st.markdown("#### Start with these questions")
starter_questions = [
    "What documents are available?",
    "List the topics covered",
    "Summarize each document",
]
starter_columns = st.columns(3)

for number, starter_question in enumerate(starter_questions):
    with starter_columns[number]:
        st.button(
            starter_question,
            key=f"starter_question_{number}",
            use_container_width=True,
            on_click=choose_suggested_question,
            args=(starter_question,),
        )

document_suggestions = get_document_suggestions(collection)

if document_suggestions:
    st.markdown("#### One question for each uploaded document")
    for number, suggested_question in enumerate(document_suggestions):
        st.button(
            suggested_question,
            key=f"document_question_{number}",
            use_container_width=True,
            on_click=choose_suggested_question,
            args=(suggested_question,),
        )

typed_question = st.chat_input("Ask a question about your indexed documents...")
question = st.session_state.pop("pending_question", None) or typed_question

if question:
    st.session_state.messages.append({"role": "user", "content": question})

    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        with st.spinner("Searching the documents..."):
            try:
                answer, sources = answer_question(question, collection)
                st.markdown(answer)

                if sources:
                    st.caption("Sources")
                    for source in sources:
                        st.caption(f"- {source}")

            except Exception as error:
                answer = f"Unable to answer the question: {error}"
                sources = []
                st.error(answer)

    st.session_state.messages.append(
        {"role": "assistant", "content": answer, "sources": sources}
    )
