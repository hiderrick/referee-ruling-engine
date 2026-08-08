# Architecture Fix: Moving from Deterministic Keywords to Structured LLM Evaluation

To fix the "Insufficient information" bug caused by the brittle keyword matching in your deterministic fallback, you need to transition your architecture from **keyword pattern matching** to **semantic fact extraction and structured evaluation**. 

Based on your system's handoff document, here is the blueprint to implement the **LLM-first JSON fact extractor + rule evaluator**. This approach will understand basketball concepts regardless of how the user phrases them, while strictly tying the final ruling to your retrieved RAG rulebook chunks.

## Step 1: Define the Structured "Play Facts" Schema
Instead of looking for specific words like `"gather"` or `"two steps"`, force an LLM to parse the user's prompt into a strict JSON schema. You can use Python's `Pydantic` library (which integrates perfectly with FastAPI and OpenAI's structured outputs).

Create a new schema in `backend/app/models.py` (or similar):

```python
from pydantic import BaseModel, Field
from typing import Optional

class PlayFacts(BaseModel):
    action: str = Field(description="The primary action occurring, e.g., 'dribbling', 'shooting', 'passing'")
    actor: str = Field(description="Who is performing the action, e.g., 'offensive player', 'defensive player'")
    timing: Optional[str] = Field(description="Timing constraints mentioned, e.g., 'after gathering', 'before the buzzer', 'for 3 seconds'")
    location: Optional[str] = Field(description="Where on the court this happens, e.g., 'backcourt', 'in the paint', 'out of bounds'")
    possession_control: Optional[str] = Field(description="State of ball control, e.g., 'two hands on ball', 'loose ball'")
    contact_type: Optional[str] = Field(description="Any physical contact, e.g., 'hand on hip', 'incidental'")
```

## Step 2: Implement the Fact Extractor
Create a new function to parse the user's raw prompt into this structured object. If you are using OpenAI, you can use their `response_format` feature.

```python
import openai
from app.models import PlayFacts

def extract_play_facts(user_prompt: str) -> dict:
    """Uses LLM to convert a messy user prompt into clean, structured facts."""
    response = openai.beta.chat.completions.parse(
        model="gpt-4o-mini", # Fast and cheap for extraction
        messages=[
            {"role": "system", "content": "You are an expert NBA referee assistant. Extract the objective facts of the play."},
            {"role": "user", "content": user_prompt}
        ],
        response_format=PlayFacts,
    )
    return response.choices[0].message.parsed
```

## Step 3: The Structured Rule Evaluator Prompt
Now that you have cleanly extracted facts, pass *both* the facts and your retrieved rulebook chunks into a strict evaluation prompt. This replaces `_deterministic_mvp_ruling(...)`.

```python
class RulingResult(BaseModel):
    verdict: str = Field(description="Must be 'Legal', 'Illegal', or 'Insufficient information'")
    explanation: str = Field(description="Brief explanation of why, citing the rule.")
    cited_rule: Optional[str] = Field(description="The exact rule number/section used to make the ruling.")

def evaluate_ruling(facts: PlayFacts, retrieved_chunks: list[str]) -> RulingResult:
    rules_text = "\n\n".join(retrieved_chunks)
    
    evaluation_prompt = f"""
    You are an NBA referee. Evaluate the following play facts against the provided official rules.
    
    PLAY FACTS:
    Action: {facts.action}
    Actor: {facts.actor}
    Timing: {facts.timing}
    Location: {facts.location}
    Control: {facts.possession_control}
    Contact: {facts.contact_type}
    
    OFFICIAL RULES:
    {rules_text}
    
    INSTRUCTIONS:
    1. If the rules explicitly allow these facts or match an exception, output verdict 'Legal'.
    2. If the rules prohibit these facts, output verdict 'Illegal'.
    3. If the rules require a condition that is missing from the facts (e.g., whether the pivot foot moved), output 'Insufficient information'.
    4. Base your answer ONLY on the provided rules.
    """

    response = openai.beta.chat.completions.parse(
        model="gpt-4o", # Use a stronger reasoning model here
        messages=[{"role": "user", "content": evaluation_prompt}],
        response_format=RulingResult,
    )
    return response.choices[0].message.parsed
```

## Step 4: Wire it together in `app/ruling.py`
Update your main logic flow to use this new pipeline, falling back to the old deterministic logic *only* if the LLM is explicitly disabled via your environment variables.

```python
def get_ruling(user_prompt: str, retrieved_chunks: list[str]) -> dict:
    # Check your environment flags
    if ENABLE_LLM_RULINGS and OPENAI_API_KEY:
        try:
            # 1. Normalize prompt to facts
            facts = extract_play_facts(user_prompt)
            
            # 2. Evaluate against RAG chunks
            result = evaluate_ruling(facts, retrieved_chunks)
            
            return {
                "verdict": result.verdict,
                "explanation": result.explanation,
                "rule": result.cited_rule
            }
        except Exception as e:
            # Log error and drop down to fallback
            print(f"LLM ruling failed: {e}")
            
    # Fallback to the old brittle logic ONLY if LLM fails or is disabled
    return _deterministic_mvp_ruling(user_prompt, retrieved_chunks)
```

## Why this fixes the bug:
1. **Phrasing Agnostic:** If a user types "picks up the dribble and hops twice" instead of "gathers and takes two steps", the Fact Extractor will map both to `action: "two steps", timing: "after gather"`.
2. **Eliminates Over-triggering "Under Review":** The LLM evaluator will intuitively understand synonyms and context, successfully returning `Legal` or `Illegal` where the strict string matches (`if "gather" in text`) previously failed.
3. **Maintains Hallucination Safety:** By forcing the LLM to map its decision directly to the `retrieved_chunks` via the prompt, you maintain the safety of your RAG pipeline without hardcoding edge cases.