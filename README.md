# Company FAQ Chatbot RAG

This project is an AI internship Task 1 submission. It is a Retrieval-Augmented
Generation (RAG) chatbot that answers questions only from selected company documents.
It demonstrates document loading, OCR, chunking, embeddings, ChromaDB retrieval,
grounded Groq answers, citations, and a 20-question evaluation.

## Objective

Build a simple FAQ chatbot that uses company PDF, DOCX, and TXT documents as its
only source of information. If the documents do not support an answer, the chatbot
returns `Answer: I don't know.` and does not show a citation.

## RAG workflow

1. Load PDF, DOCX, and TXT documents.
2. Use normal PDF text extraction and Tesseract OCR for image-only PDF pages.
3. Clean extra spaces while preserving meaningful paragraphs.
4. Split documents with `RecursiveCharacterTextSplitter` using 350 characters and
   50-character overlap.
5. Create embeddings with `all-MiniLM-L6-v2` and store them in ChromaDB.
6. Retrieve the top three relevant chunks for a question.
7. Ask Groq `openai/gpt-oss-20b` to answer only from those chunks.
8. Validate the model's source IDs before displaying citations.

## Technologies

- Python and Jupyter Notebook
- LangChain document loaders and text splitter
- SentenceTransformers `all-MiniLM-L6-v2`
- ChromaDB
- Groq `openai/gpt-oss-20b`
- Streamlit
- PyPDF, Tesseract OCR, and Poppler

## Project structure

```text
TASK-01/
├── RAG_Development.ipynb
├── app.py
├── documents/                 # Sample documents for notebook development
├── chroma_db/                 # Notebook ChromaDB data, created automatically
├── chroma_db_app/             # Streamlit upload-session ChromaDB data
├── reports/
│   ├── task1_test_report.csv
│   └── task1_test_report.md
├── .env                       # Your secret key; never commit it
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Installation

1. Create and activate a virtual environment.

2. Install project packages:

```bash
pip install -r requirements.txt
```

3. Copy `.env.example` to `.env`, then add your key:

```text
GROQ_API_KEY=your_groq_api_key_here
```

Never share or commit the `.env` file.

## OCR setup for scanned PDFs

Normal PDFs work without OCR. For scanned or image-only PDFs, install both Tesseract
and Poppler, then make their command folders available in your computer's PATH.

- Windows: install [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) and
  download a Poppler for Windows build. Add Tesseract's installation folder and
  Poppler's `Library/bin` folder to PATH.
- macOS: `brew install tesseract poppler`
- Ubuntu/Debian: `sudo apt install tesseract-ocr poppler-utils`

Restart the terminal after changing PATH. The app will show a file-specific message
if OCR cannot process a scanned PDF.

## Run the notebook

Place 5 to 10 sample PDF, DOCX, or TXT files in `documents/`. Nested folders are
supported. Open `RAG_Development.ipynb` from the project folder and run cells from
top to bottom. The notebook compares 250/30, 350/50, and 500/75 chunk settings, then
uses 350/50 for indexing.

To run the evaluation after the Groq key is configured, run:

```python
results = run_evaluation()
```

The notebook writes `reports/task1_test_report.csv` and
`reports/task1_test_report.md`. A live API error marks unrun questions as `Blocked`;
it does not create a false score.

## Run the Streamlit app

```bash
streamlit run app.py
```

Use the sidebar to choose one of these options, then select **Process and index**:

- **Files**: select individual PDF, DOCX, or TXT files.
- **Folder**: select one folder; supported files in nested folders are included.
- **ZIP archive**: select a ZIP containing supported files and folders.

The app searches only the documents selected in that session. It shows the indexed
document and chunk counts, skips individual broken files without stopping the rest,
keeps chat history, and lets you remove the current knowledge base or clear chat
history.

## Important implementation decisions

- The notebook uses the project `documents/` folder for development and evaluation.
  The Streamlit app deliberately uses only files selected by the user.
- Both use the same chunk configuration, embedding model, collection name,
  relevance threshold, Groq model, and citation rules.
- The notebook uses `chroma_db` for the fixed development documents. The Streamlit
  app uses `chroma_db_app` for uploaded session documents. This keeps an app upload
  from replacing the notebook development index. Each workflow replaces only its own
  `company_faq_chatbot` collection, preventing duplicate records.
- The relevance threshold prevents clearly unrelated text from being sent to Groq.
- A response is shown with citations only when every cited source ID exists in the
  retrieved context. This prevents invented citations.

## Known limitations

- OCR depends on Tesseract and Poppler being installed locally.
- The relevance threshold may need adjustment for a different document set.
- A live evaluation requires internet access, a valid Groq API key, and available
  Groq service capacity.
- The project uses temporary uploaded files for processing; it does not copy uploads
  into the project folder.
