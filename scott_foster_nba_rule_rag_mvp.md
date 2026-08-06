# Scott Foster NBA Rule RAG

## Project Overview

Scott Foster NBA Rule RAG is a basketball rules assistant that helps users determine whether a described NBA play is legal.

A user can enter a situation such as:

> A player gathers the ball, takes three steps, and then shoots. Is this legal?

The application retrieves relevant sections from the official NBA rulebook and generates a citation-backed ruling explaining:

- Whether the play is legal
- What violation or foul may have occurred
- Which NBA rule applies
- What assumptions affect the ruling
- How confident the system is in its answer

The interface will use a playful, cartoon-inspired basketball referee theme.

---

## MVP Scope

The MVP is a **text-based NBA rules RAG application**.

The MVP will only support questions written by the user. It will not analyze uploaded videos and will not attempt to imitate Scott Foster's personality or speaking style.

### MVP User Flow

1. The user describes a basketball play or rules situation.
2. The backend converts the question into an embedding.
3. The system retrieves the most relevant NBA rulebook sections.
4. The retrieved rules are provided to a large language model.
5. The model returns a structured ruling with citations.
6. The frontend displays the ruling in a referee-review format.

Example question:

> A defender hits a shooter's wrist after the ball is released. Is that a foul?

Example response:

- **Ruling:** Likely defensive foul
- **Explanation:** Contact with the shooter's wrist may be illegal when it affects the shooting motion or follow-through.
- **Relevant Rule:** Rule 12, Fouls and Penalties
- **Assumptions:** The contact was not incidental.
- **Confidence:** 85%
- **Source:** Link to the relevant NBA rulebook section

---

## MVP Goals

The MVP should:

- Answer natural-language questions about NBA rules
- Retrieve relevant official NBA rulebook sections
- Produce grounded answers based on retrieved text
- Cite the rule number, section, and source
- Explain assumptions when the situation is ambiguous
- Avoid making unsupported rulings
- Ask for missing details when the ruling depends on additional context
- Provide a simple and entertaining referee-themed user experience

---

## Non-Goals for the MVP

The following features are **not part of the MVP**:

- Video upload or video analysis
- Automatic foul or violation detection from game footage
- Player, ball, court, or pose tracking
- Scott Foster voice imitation
- Scott Foster personality imitation
- Responses written in Scott Foster's speaking style
- Training or fine-tuning on referee announcements
- Live game analysis
- Real-time camera analysis
- Audio transcription from NBA broadcasts
- Historical referee tendency analysis

These are possible later additions after the text-based RAG system is accurate and reliable.

---

## Core Architecture

```text
User Question
    |
    v
Frontend
    |
    v
Backend API
    |
    v
Question Embedding
    |
    v
Hybrid Rule Retrieval
    |
    +-- Vector Similarity Search
    |
    +-- Keyword and Rule Number Search
    |
    v
Relevant NBA Rule Chunks
    |
    v
LLM Ruling Generation
    |
    v
Structured, Citation-Backed Response
```

---

## Data Source

The primary MVP data source will be the official NBA rulebook.

Each rule should be stored with metadata such as:

```json
{
  "season": "2025-26",
  "rule_number": "12",
  "rule_title": "Fouls and Penalties",
  "section": "Section I",
  "subsection": "Personal Fouls",
  "rule_text": "Official rule text",
  "penalty": "Associated penalty",
  "source_url": "Official NBA source",
  "document_type": "official_rule"
}
```

The application should preserve the structure of the rulebook instead of splitting it into arbitrary fixed-size chunks.

Recommended chunk boundaries include:

- Individual rules
- Rule sections
- Rule subsections
- Definitions
- Penalties
- Exceptions
- Official comments or interpretations

---

## Retrieval Strategy

The MVP should use hybrid retrieval.

### Vector Search

Vector search helps retrieve rules that are semantically related to the user's description even when the user does not use official NBA terminology.

For example, a user may say:

> The player moved both feet before dribbling.

The relevant rule may use terms such as:

- Pivot foot
- Traveling
- Beginning a dribble
- Control of the ball

### Keyword Search

Keyword and full-text search help retrieve exact terms, rule numbers, and specific phrases.

Example searches:

- Traveling
- Restricted area
- Rule 10
- Goaltending
- Legal guarding position

### Metadata Filtering

Retrieval may also filter or rank chunks using:

- Season
- Rule number
- Rule category
- Violation type
- Foul type
- Penalty type
- Document type

---

## Response Format

The backend should return a predictable structured response.

```json
{
  "ruling": "Illegal",
  "call": "Traveling violation",
  "explanation": "The player returned the established pivot foot to the floor before releasing the ball.",
  "rule_number": "Rule 10",
  "section": "Section XIII",
  "penalty": "Loss of possession",
  "assumptions": [
    "The player had already gathered the ball",
    "The left foot was the established pivot foot"
  ],
  "missing_information": [],
  "confidence": 0.91,
  "citations": [
    {
      "title": "NBA Rule 10",
      "source_url": "Official NBA rulebook URL"
    }
  ]
}
```

When the question does not contain enough information, the system should not guess.

Example:

```json
{
  "ruling": "Insufficient information",
  "call": null,
  "explanation": "The ruling depends on when the player gathered the ball.",
  "assumptions": [],
  "missing_information": [
    "Was the ball gathered before or after the first step?"
  ],
  "confidence": 0.42,
  "citations": []
}
```

---

## Frontend

The frontend should use a cartoon-inspired basketball referee theme.

### Main Screen

The main screen should include:

- Project title
- Short explanation
- Text area for describing a play
- Example questions
- Review button
- Loading animation representing an official review

### Results Screen

The results screen should include:

- Call on the play
- Legal or illegal ruling
- Rule explanation
- Official rule citation
- Penalty
- Assumptions
- Missing information
- Confidence score
- Link to the original rule source

Possible interface labels:

- **Official Review**
- **Call on the Floor**
- **After Review**
- **The Ruling**
- **Relevant Rule**
- **Challenge Result**

The MVP may include an original cartoon referee character, but that character should not be presented as Scott Foster.

---

## Suggested Technology Stack

### Frontend

- Next.js
- TypeScript
- Tailwind CSS
- shadcn/ui

### Backend

- Python
- FastAPI
- Pydantic

### Database and Retrieval

- PostgreSQL
- pgvector
- PostgreSQL full-text search

### AI

- OpenAI embeddings
- Large language model for grounded response generation

### Deployment

- Vercel for the frontend
- Railway, Render, or another container platform for the backend
- Managed PostgreSQL database

---

## Backend Endpoints

### Ask a Rules Question

```http
POST /api/v1/rulings
```

Example request:

```json
{
  "question": "A defender touches the rim while the ball is on it. Is that legal?"
}
```

Example response:

```json
{
  "ruling": "Illegal",
  "call": "Basket interference",
  "explanation": "A player may not touch the basket or rim while the ball is on or within the basket.",
  "rule_number": "Rule 11",
  "section": "Basket Interference and Goaltending",
  "penalty": "The appropriate scoring or possession penalty is applied.",
  "assumptions": [
    "The ball was still live"
  ],
  "missing_information": [],
  "confidence": 0.89,
  "citations": []
}
```

### Retrieve Source Details

```http
GET /api/v1/rules/{rule_id}
```

This endpoint returns the complete stored rule and its source metadata.

---

## RAG Prompt Requirements

The model should be instructed to:

- Use only the retrieved NBA rules as authoritative evidence
- Never invent a rule number or section
- Clearly distinguish facts from assumptions
- State when the provided situation is ambiguous
- Ask for missing information when necessary
- Include citations for every final ruling
- Avoid claiming certainty when the evidence is incomplete
- Prefer an insufficient-information response over an unsupported answer

---

## Evaluation

The MVP should include a test dataset of basketball scenarios.

Each test case should contain:

```json
{
  "question": "A player ends their dribble and takes three steps before shooting.",
  "expected_call": "Traveling",
  "expected_rule": "Rule 10",
  "required_keywords": [
    "gather",
    "pivot",
    "traveling"
  ]
}
```

Useful evaluation metrics include:

- Correct rule retrieval
- Correct violation or foul classification
- Citation accuracy
- Unsupported-claim rate
- Missing-information detection
- Response consistency
- Retrieval precision
- Retrieval recall

Test categories should include:

- Traveling
- Double dribble
- Goaltending
- Basket interference
- Charging
- Blocking
- Shooting fouls
- Flagrant fouls
- Technical fouls
- Out-of-bounds plays
- Backcourt violations
- Shot-clock violations
- Three-second violations
- Coach's Challenge eligibility

---

## MVP Development Plan

### Phase 1: Rulebook Ingestion

- Collect the official NBA rulebook
- Parse its rule hierarchy
- Clean the text
- Preserve source URLs
- Store structured rule chunks
- Generate embeddings

### Phase 2: Retrieval

- Implement vector similarity search
- Implement PostgreSQL full-text search
- Combine and rerank results
- Return source metadata with each result

### Phase 3: Ruling Generation

- Create the grounded generation prompt
- Define the structured response schema
- Add assumptions and missing-information handling
- Validate citations before returning an answer

### Phase 4: Frontend

- Build the referee-themed question interface
- Build the official-review results interface
- Display citations and confidence
- Add example questions
- Add loading and error states

### Phase 5: Evaluation and Deployment

- Build the rules scenario test set
- Measure retrieval and answer accuracy
- Fix common failure cases
- Deploy the frontend, backend, and database
- Add logging and basic monitoring

---

## Future Feature: Referee Personality Mode

**This feature will be added later and is explicitly outside the MVP.**

A later version may generate a second version of the answer that resembles the structure and tone of an NBA referee announcing the result of a replay review.

The factual ruling should still be generated first using the neutral rules engine.

```text
Rule Retrieval
    |
    v
Neutral, Citation-Backed Ruling
    |
    v
Optional Referee Announcement Formatter
```

Possible future data sources include:

- Publicly available Coach's Challenge announcements
- Official NBA replay explanations
- Pool-reporter transcripts
- Referee interviews
- Mic'd-up referee footage
- Broadcast transcripts

The application should avoid presenting generated text as an authentic Scott Foster quote. A public-facing version could call this feature:

- Courtside Announcement Mode
- Veteran Referee Mode
- Replay Review Mode

The personality layer must never replace or alter the underlying rule citations and factual ruling.

---

## Future Feature: Video Analysis

**This feature will be added later and is explicitly outside the MVP.**

A later version may allow users to upload a short basketball video and receive a list of possible rule violations.

Possible future workflow:

```text
Video Upload
    |
    v
Frame Extraction
    |
    v
Player and Ball Analysis
    |
    v
Timeline of Detected Events
    |
    v
Rule Retrieval
    |
    v
Potential Violation Report
```

Potential components include:

- FFmpeg for video processing
- OpenCV for frame extraction
- Pose estimation
- Object tracking
- Ball tracking
- Vision-language models
- User clarification questions
- Confidence scoring

Video analysis is significantly more difficult than text-based rule retrieval because rulings may depend on accurately determining:

- When the ball was gathered
- Which foot became the pivot foot
- Whether contact occurred
- Whether contact was incidental
- Whether the defender established legal guarding position
- Whether the ball touched the rim
- Whether a player was inside the restricted area
- Whether the ball or player was out of bounds

Video results should be presented as possible violations rather than guaranteed official rulings.

Example:

> Potential traveling violation detected with 72% confidence. Confirm whether the ball was gathered before the player's left foot landed.

---

## Future Roadmap

1. Complete the text-based NBA rulebook RAG MVP.
2. Add official replay examples and Coach's Challenge decisions as additional retrieval sources.
3. Add optional referee-announcement formatting.
4. Add short-video upload and event extraction.
5. Add user-assisted corrections for ambiguous video events.
6. Evaluate the system against labeled basketball clips.
7. Explore live or near-real-time analysis only after the uploaded-video system is reliable.

---

## MVP Success Criteria

The MVP is complete when:

- A user can submit a written NBA rules question
- The system retrieves relevant official rules
- The system returns a clear ruling or requests missing information
- Every supported ruling includes an official citation
- The system does not invent rule numbers
- The user can open the original rule source
- The interface clearly communicates assumptions and confidence
- The application is deployed and usable
- Video analysis is not required
- Scott Foster personality imitation is not required

---

## Summary

The MVP is a text-only, citation-backed NBA rules assistant powered by retrieval-augmented generation.

Its primary purpose is to accurately connect user-described basketball situations to the relevant official NBA rules.

Scott Foster-inspired personality responses and uploaded-video analysis are separate future features. They should only be developed after the core rule retrieval and ruling system has been tested for accuracy and reliability.
