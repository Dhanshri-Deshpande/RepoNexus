# 🧠 AI-Powered Repository Intelligence Platform
**Comprehensive Technical Report & Architecture Documentation**

---

## 1. Introduction & Problem Statement
In enterprise environments, software repositories grow exponentially. Over time, codebases accumulate technical debt, undocumented legacy modules, and complex, tangled dependencies. When a new developer joins a team, understanding this architecture takes months. When a developer modifies a core file, predicting exactly what downstream services will break is often a guessing game. 

Traditional static analysis tools (like linters or SonarQube) fail to solve this because they are **context-blind**. They scan files in isolation, generating hundreds of warning flags without understanding the holistic architecture of the project or the historical context of the Git repository.

**The Solution:** An intelligent platform that treats a repository not as a collection of text files, but as a mathematical graph and a vector space.

---

## 2. Research Gap
1. **Isolated Analysis:** Current tools cannot answer *"If I modify `payment.py`, will `checkout.js` break?"* because they do not build cross-file dependency graphs.
2. **Ignoring Historical Data:** A file edited 50 times by 10 developers is highly volatile. Standard analyzers do not factor Git commit history into their risk assessments.
3. **The "Black Box" of Code:** Developers cannot ask standard tools open-ended questions about business logic.

---

## 3. Project Objectives
1. **Repository Digital Twin:** Parse abstract syntax trees to map every function and module into a NetworkX directed graph.
2. **Change Impact Predictor:** Calculate the blast radius of any proposed code change before it happens.
3. **Risk Hotspot Detection:** Analyze Git history to score files based on collaboration complexity and historical bug fixes.
4. **Unified Health Score:** Aggregate architecture, maintainability, and quality metrics into a single `0-100` score.
5. **AI Codebase Q&A (RAG):** Enable natural language querying of the repository using localized vector embeddings.

---

## 4. Visualized System Architecture

```mermaid
graph TD
    classDef frontend fill:#3b82f6,stroke:#2563eb,stroke-width:2px,color:#fff;
    classDef backend fill:#10b981,stroke:#059669,stroke-width:2px,color:#fff;
    classDef ai fill:#8b5cf6,stroke:#7c3aed,stroke-width:2px,color:#fff;
    classDef database fill:#f59e0b,stroke:#d97706,stroke-width:2px,color:#fff;

    User([👤 Developer / User]) -->|Submits Repo URL| UI
    
    subgraph Frontend Layer
        UI[Next.js / React Dashboard]:::frontend
    end

    UI -->|REST API Calls| API
    
    subgraph Backend Core Engine (FastAPI)
        API[FastAPI Router]:::backend
        
        API -->|Trigger Clone| GitMan[Git Repository Manager]:::backend
        GitMan --> GitRepo[(Local .git Storage)]:::database
        
        API --> AST[AST Parser Engine]:::backend
        AST --> GraphBuilder[NetworkX Graph Builder]:::backend
        
        API --> GitAnalyzer[Git History Risk Analyzer]:::backend
    end

    subgraph Artificial Intelligence Layer (RAG)
        API --> Splitter[Recursive Text Splitter]:::ai
        Splitter --> Embedder[all-MiniLM-L6-v2 Embedder]:::ai
        Embedder --> Chroma[(ChromaDB Vector DB)]:::database
        Chroma --> Retriever[Cosine Similarity Retriever]:::ai
        Retriever --> LLM[Large Language Model]:::ai
    end
    
    subgraph Intelligence Outputs
        GraphBuilder --> Impact[Change Impact Predictor]:::backend
        GraphBuilder & GitAnalyzer --> Health[Overall Health Aggregator]:::backend
        LLM --> QA[AI Codebase Q&A]:::backend
    end

    Impact & Health & QA --> UI
```

---

## 5. Visualized Project Data Flow

```mermaid
sequenceDiagram
    autonumber
    actor Developer
    participant UI as Web Dashboard
    participant API as FastAPI
    participant Graph as NetworkX Engine
    participant Git as GitPython Engine
    participant RAG as ChromaDB / LLM

    Developer->>UI: View Repository Dashboard
    UI->>API: GET /health/{repo_id}
    
    par Parallel Processing
        API->>Graph: Calculate Graph Density
        API->>Git: Analyze Commit Hotspots
    end
    
    Graph-->>API: Architecture Score (91/100)
    Git-->>API: Maintainability Score (84/100)
    API-->>UI: Aggregate Score: 83/100

    Developer->>UI: Ask: "How does routing work?"
    UI->>API: POST /qa {question}
    API->>RAG: Vector Search for "routing"
    RAG-->>API: Return Top 3 Code Chunks
    API-->>UI: LLM Explanation + Source Code
```

---

## 6. Proposed Methodology & Innovations

### Innovation 1: AST Parsing & Digital Twin Builder
The system parses Python files into Abstract Syntax Trees (AST). It extracts `import` statements and `ast.Call` nodes. This data is fed into `NetworkX` to create a directed graph where Nodes are files/functions, and Edges are dependencies.

### Innovation 2: Blast Radius (Impact) Predictor
Using the generated Digital Twin, when a developer targets a file for editing, the system uses reverse topological traversal (`nx.ancestors`) to highlight every upstream file that relies on the target.

### Innovation 3: Git-History-Based Hotspot Detection
A custom algorithm scans the `git log`. 
* **Formula:** `Risk Score = (Total Changes * 1) + (Unique Authors * 2) + (Bugfix Commits * 5)`
* **Rationale:** A file touched by 15 different developers attempting to fix bugs is statistically a "Code Smell" and a high-risk hotspot.

### Innovation 4: Algorithmic Health Scoring
A weighted mathematical model combining:
* **Architecture (25%):** Penalizes high dependency coupling.
* **Maintainability (30%):** Penalizes high volumes of Git Hotspots.
* **Code Quality (20%):** Evaluates function complexity.

### Innovation 5: 100% Local RAG Pipeline
Code is split into chunks of 1000 characters using `RecursiveCharacterTextSplitter`. It is embedded into vectors using HuggingFace's `all-MiniLM-L6-v2` (running locally on the CPU) and stored in ChromaDB. Queries are resolved via Cosine Similarity, entirely bypassing the need for paid API keys during context retrieval.

---

## 7. Future Enhancements & Advanced Innovations
* **Developer Knowledge Mapping:** Using the Git-AST intersection to identify the "Subject Matter Expert" (SME) for any given module in the repository.
* **Semantic Code Duplication Detection:** Using ChromaDB embeddings to identify functions that share similar mathematical vectors (meaning they do the same logical task) even if the variable names and syntax are completely different.
* **Automated "Self-Healing" Pull Requests:** When the API identifies a high-risk vulnerability hotspot, it uses generative AI to write the corrected code and automatically opens a GitHub Pull Request for the developer to review.

---

## 8. Tools & Tech Stack
* **Backend:** Python 3.13, FastAPI, Uvicorn
* **Data Processing:** NetworkX (Graphs), GitPython (VCS), AST (Parsing)
* **AI Engine:** LangChain, ChromaDB, Sentence-Transformers
* **Database:** PostgreSQL (SQLAlchemy)
* **Frontend (Planned):** Next.js, React Flow (for Graph Visualization)
