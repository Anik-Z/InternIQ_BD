"""Provider-agnostic AI services with a safe deterministic fallback and lexical RAG."""
from __future__ import annotations
import json, os, re, urllib.request, urllib.error
from collections import Counter
from typing import Any

STOP = {"the","and","for","with","that","this","from","your","you","are","can","how","what","about","into","have","has","will","would","should","their","they","them","our","use","using","role","internship"}

def tokens(value: str) -> list[str]:
    return [x for x in re.findall(r"[a-zA-Z0-9+#.]{2,}", (value or "").lower()) if x not in STOP]

def retrieve(question: str, documents: list[dict[str, Any]], limit: int = 5) -> list[dict[str, Any]]:
    q = Counter(tokens(question))
    if not q: return []
    ranked=[]
    for doc in documents:
        body=f"{doc.get('title','')} {doc.get('content','')}"
        words=Counter(tokens(body))
        overlap=sum(min(count, words.get(term,0)) for term,count in q.items())
        if overlap:
            ranked.append((overlap/(sum(q.values())**0.5), doc))
    ranked.sort(key=lambda x:x[0], reverse=True)
    return [d for _,d in ranked[:limit]]

class AIProvider:
    def __init__(self):
        self.base=os.getenv("AI_BASE_URL", "").strip().rstrip("/")
        self.key=os.getenv("AI_API_KEY", "").strip()
        self.model=os.getenv("AI_MODEL", "").strip()
        self.timeout=int(os.getenv("AI_TIMEOUT_SECONDS", "25"))

    @property
    def configured(self) -> bool:
        return bool(self.base and self.key and self.model)

    def complete(self, system: str, user: str, max_tokens: int=900) -> str:
        if not self.configured: raise RuntimeError("AI provider is not configured")
        if not self.base.startswith("https://") and not self.base.startswith("http://127.0.0.1") and not self.base.startswith("http://localhost"):
            raise RuntimeError("AI_BASE_URL must use HTTPS (localhost is allowed for development)")
        url=self.base if self.base.endswith("/chat/completions") else self.base+"/chat/completions"
        payload={"model":self.model,"temperature":0.2,"max_tokens":max_tokens,"messages":[{"role":"system","content":system},{"role":"user","content":user}]}
        req=urllib.request.Request(url,data=json.dumps(payload).encode(),headers={"Authorization":f"Bearer {self.key}","Content-Type":"application/json"},method="POST")
        try:
            # URL scheme restricted to HTTPS or localhost above.
            with urllib.request.urlopen(req,timeout=self.timeout) as res:  # nosec B310
                data=json.loads(res.read(2_000_000).decode())
            return str(data["choices"][0]["message"]["content"]).strip()
        except (urllib.error.URLError, KeyError, ValueError, IndexError, TimeoutError) as exc:
            raise RuntimeError("AI provider request failed; retry later") from exc

provider=AIProvider()

def assistant_answer(question: str, contexts: list[dict[str, Any]]) -> tuple[str,str]:
    if provider.configured:
        context="\n\n".join(f"[{i+1}] {d['title']}\n{d['content'][:3500]}\nSource: {d.get('source_url') or 'InternIQ BD approved database'}" for i,d in enumerate(contexts))
        try:
            answer=provider.complete("You are InternIQ BD's career preparation assistant. Use the supplied context for platform-specific claims. If the context does not support a fact, say you cannot verify it. Clearly label general advice. Never invent company facts, vacancies, deadlines or salary details.",f"CONTEXT:\n{context or 'No matching approved platform context was found.'}\n\nQUESTION: {question}")
            return answer,"llm_rag"
        except RuntimeError:
            pass
    if contexts:
        bullets="\n".join("• " + d["title"] + ": " + re.sub(r"\s+", " ", d["content"])[:420] for d in contexts[:3])
        return ("I found these relevant approved platform records:\n"+bullets+"\n\nUse the source links below to verify details. General preparation advice: compare the role requirements with your current skills, then prepare one practical example for each important requirement."),"retrieval_fallback"
    return ("I don't have a matching approved source in the InternIQ BD knowledge base yet, so I can't verify a company-specific answer. For general preparation, identify the role's required skills, prepare examples from your projects, and verify vacancy details on the employer's official career page."),"no_context_fallback"

def analyze_cv(cv_text: str, target_role: str, required_skills: list[str]) -> dict:
    text=cv_text[:16000]
    found=[]; missing=[]
    normalized=text.lower()
    for skill in required_skills[:40]:
        if skill.lower() in normalized: found.append(skill)
        else: missing.append(skill)
    feedback=None; mode="deterministic_fallback"
    if provider.configured:
        try:
            feedback=provider.complete("You are a careful CV coach. Do not infer qualifications or experience not present in the supplied CV. Return practical feedback with sections: strengths, gaps, suggested edits, and next actions. Avoid discriminatory or protected-attribute inferences.",f"TARGET ROLE: {target_role}\nROLE SKILLS: {', '.join(required_skills)}\nCV TEXT:\n{text}",700)
            mode="llm"
        except RuntimeError:
            feedback=None
    if feedback is None:
        feedback=(f"Target role: {target_role}\n\nMatched skills: {', '.join(found) or 'No exact skill matches detected.'}\n\nPotential gaps: {', '.join(missing) or 'No missing listed skills detected.'}\n\nSuggestions: quantify genuine project outcomes; describe your own contribution; move the most role-relevant projects and skills higher; check spelling, dates and links. Exact keyword matching can miss equivalent wording, so review the result manually.")
    return {"target_role":target_role,"matched_skills":found,"potential_gaps":missing,"feedback":feedback,"evaluation_mode":mode,"privacy_note":"CV text is not stored in InternIQ BD. If an external AI provider is configured, the text is sent to that provider; review its data-retention terms before use."}

def evaluate_answers(questions: list[str], answers: list[str]) -> dict:
    if provider.configured:
        prompt="Evaluate each interview answer using a 0-5 rubric for relevance, correctness, evidence/examples, structure, and clarity. Return concise actionable feedback, per-question scores and an overall score out of 100. Do not claim factual correctness beyond what can be assessed."
        try:
            raw=provider.complete("You are a fair internship interview coach. Be constructive, specific and avoid judging accent, identity or protected traits. "+prompt,"\n\n".join(f"Q{i+1}: {q}\nA{i+1}: {a}" for i,(q,a) in enumerate(zip(questions,answers))),1000)
            return {"score":None,"feedback":raw,"evaluation_type":"llm_rubric","rubric":["relevance","technical_or_role_accuracy","evidence","structure","clarity"]}
        except RuntimeError:
            pass
    rows=[]; total=0
    for q,a in zip(questions,answers):
        words=tokens(a); score=0
        if len(words)>=25: score+=1
        if len(words)>=55: score+=1
        if re.search(r"\b(for example|for instance|I built|I developed|I handled|result|because|therefore)\b",a,re.I): score+=1
        if re.search(r"\b(role|project|skill|customer|user|api|database|team|deadline|test|research|market)\b",a,re.I): score+=1
        if len(a.strip())>=35: score+=1
        total+=score
        rows.append({"question":q,"score_out_of_5":score,"feedback":"Add a specific example and explain your own action and result." if score<4 else "Good level of detail. Make sure the example directly answers the question."})
    overall=round(total/(max(1,len(rows))*5)*100)
    return {"score":overall,"feedback":"This is a structured practice rubric based on relevance signals, examples and answer detail. It is not a verified assessment of factual correctness. Review the per-question feedback and improve weak answers.","question_feedback":rows,"evaluation_type":"local_rubric_fallback","rubric":["answer relevance","detail","example/evidence","role-related content","clarity"]}
