"""Gemini API client wrapper using google-genai."""

import hashlib
import logging
import math
import time
from typing import Any, Literal, TypeVar, get_args, get_origin

from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

from app import db
from app.config import settings
from app.schemas import (
    BomLine,
    ConditionReport,
    Defect,
    Idea,
    MaterialQty,
    Plan,
    PlanStep,
    RankedIdea,
)

logger = logging.getLogger("secondlife.llm")
T = TypeVar("T", bound=BaseModel)

# Retry delays (seconds) for transient 429 rate-limit / 503 overload errors.
_RETRY_WAITS = (1.0, 2.0, 4.0)


def _get_client() -> genai.Client:
    """Create a Gemini client using the API key from backend/.env."""
    api_key = settings.GEMINI_API_KEY.strip()
    if not api_key or api_key == "paste_your_key_here":
        raise RuntimeError(
            "GEMINI_API_KEY is not configured. Set it in backend/.env or set MOCK_LLM=true."
        )
    return genai.Client(api_key=api_key)


def _is_retryable_api_error(exc: Exception) -> bool:
    """Return True when Gemini returns HTTP 429 or 503."""
    if isinstance(exc, errors.APIError):
        return exc.code in (429, 503)
    msg = str(exc)
    return "429" in msg or "503" in msg


def _call_with_retry(fn: Any, *, agent: str, model: str) -> Any:
    """Run a Gemini SDK call with up to 3 retries on 429/503 and log latency."""
    start = time.perf_counter()
    last_exc: Exception | None = None

    for attempt in range(len(_RETRY_WAITS) + 1):
        try:
            result = fn()
            latency_ms = (time.perf_counter() - start) * 1000.0
            usage = getattr(result, "usage_metadata", None)
            prompt_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
            completion_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
            logger.info(
                "llm_call agent=%s model=%s latency_ms=%.1f status=ok",
                agent or "unknown",
                model,
                latency_ms,
            )
            db.log_llm_call(
                agent=agent or "unknown",
                model=model,
                latency_ms=latency_ms,
                ok=True,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            )
            return result
        except Exception as exc:
            last_exc = exc
            if _is_retryable_api_error(exc) and attempt < len(_RETRY_WAITS):
                wait_s = _RETRY_WAITS[attempt]
                logger.warning(
                    "llm_retry agent=%s model=%s attempt=%d wait_s=%.1f error=%s",
                    agent or "unknown",
                    model,
                    attempt + 1,
                    wait_s,
                    exc,
                )
                time.sleep(wait_s)
                continue
            latency_ms = (time.perf_counter() - start) * 1000.0
            logger.error(
                "llm_call agent=%s model=%s latency_ms=%.1f status=fail error=%s",
                agent or "unknown",
                model,
                latency_ms,
                exc,
            )
            db.log_llm_call(
                agent=agent or "unknown",
                model=model,
                latency_ms=latency_ms,
                ok=False,
            )
            raise

    raise RuntimeError(f"Gemini call failed after retries: {last_exc}")


def _mock_wooden_crate(schema: type[T], prompt: str = "") -> T:
    """Return deterministic mock data for a wooden crate matching the given schema."""
    if schema is ConditionReport:
        return ConditionReport(
            object="wooden crate",
            category="storage",
            materials=["pine wood", "steel nails"],
            defects=[
                Defect(type="loose_joint", severity=0.6, location="left corner"),
                Defect(type="scratch", severity=0.4, location="top panel"),
            ],
            damage_score=0.648,
            confidence=0.92,
            image_quality="good",
            hazard_hints=[],
        )  # type: ignore[return-value]

    if schema is Idea:
        return Idea(
            id="mock-wooden-crate-organizer",
            title="Sanded Wooden Desk Organizer",
            summary="Tighten loose nails, sand rough splinters, and turn the crate into a desk organizer.",
            ladder_level="repurpose",
            tools_needed=["hammer", "sandpaper"],
            skill_level=0,
            materials=[
                MaterialQty(material_id="wood_glue_small", qty=1),
                MaterialQty(material_id="sandpaper_sheet", qty=2),
            ],
            est_hours=1.5,
            tags=["wooden crate", "desk organizer", "beginner"],
            source_card_ids=["kb002"],
            quality=0.88,
        )  # type: ignore[return-value]

    if schema is Plan:
        return Plan(
            idea_id="mock-wooden-crate-organizer",
            steps=[
                PlanStep(
                    n=1,
                    text="Re-nail the loose left corner joint and reinforce with wood glue.",
                    tools=["hammer"],
                    minutes=20,
                    safety="Check for protruding nail tips before pressing.",
                ),
                PlanStep(
                    n=2,
                    text="Sand rough surfaces and scratched edges until smooth.",
                    tools=["sandpaper"],
                    minutes=35,
                    safety="Wear a dust mask while sanding wood.",
                ),
            ],
            bom=[
                BomLine(
                    material_id="wood_glue",
                    name="PVA Wood Glue (100ml)",
                    qty=1,
                    unit_cost_lo=60,
                    unit_cost_hi=90,
                    owned=False,
                ),
                BomLine(
                    material_id="sandpaper_sheet",
                    name="Medium Grit Sandpaper",
                    qty=2,
                    unit_cost_lo=20,
                    unit_cost_hi=30,
                    owned=True,
                ),
            ],
            cost_lo=60.0,
            cost_hi=90.0,
            co2e_saved_kg=2.4,
            difficulty="beginner",
            total_hours=1.0,
            safety_notes=["Wear a dust mask and eye protection when sanding."],
        )  # type: ignore[return-value]

    if schema is RankedIdea:
        mock_idea = _mock_wooden_crate(Idea)
        return RankedIdea(
            idea=mock_idea,
            score=0.85,
            feature_scores={"f_b": 1.0, "f_t": 1.0, "f_s": 1.0, "f_p": 0.8},
            why=["Fits under budget", "Uses hammer and sandpaper you own"],
        )  # type: ignore[return-value]

    if schema.__name__ == "RawPlanDraft":
        return schema.model_validate(
            {
                "steps": [
                    {
                        "n": 1,
                        "text": "Put on a dust mask and check the crate for loose or protruding nails.",
                        "tools": ["hammer"],
                        "minutes": 10,
                        "safety": "Keep fingers clear of nail tips while tapping.",
                    },
                    {
                        "n": 2,
                        "text": "Apply wood glue to the loose corner joint and tap nails flush.",
                        "tools": ["hammer"],
                        "minutes": 20,
                        "safety": "Wipe excess glue with a damp cloth.",
                    },
                    {
                        "n": 3,
                        "text": "Sand rough edges and splinters along the wood grain until smooth.",
                        "tools": ["sandpaper"],
                        "minutes": 30,
                        "safety": "Wear a dust mask and work in a ventilated area.",
                    },
                ],
                "bom": [
                    {"material_id": "wood_glue_small", "qty": 1},
                    {"material_id": "sandpaper_sheet", "qty": 2},
                ],
                "safety_notes": [
                    "Wear a dust mask and safety glasses while sanding wood.",
                    "Work in a well-ventilated spot and keep tools away from young children.",
                ],
                "difficulty": "beginner",
            }
        )

    if schema.__name__ == "IdeaList":
        mock_ideas = [
            Idea(
                id="idea_1",
                title="Reinforced Wooden Crate Storage Bin",
                summary="Re-nail the loose corner joint, glue seams, and sand rough splinters for book storage.",
                ladder_level="repair",
                tools_needed=["hammer", "sandpaper"],
                skill_level=0,
                materials=[MaterialQty(material_id="wood_glue_small", qty=1), MaterialQty(material_id="nails_pack", qty=1)],
                est_hours=1.0,
                tags=["storage", "repair"],
                source_card_ids=["kb001"],
                quality=0.9,
            ),
            Idea(
                id="idea_2",
                title="Divided Wooden Crate Desk Organizer",
                summary="Sand the crate smooth and glue cardboard dividers inside for pens and notebooks.",
                ladder_level="repurpose",
                tools_needed=["sandpaper", "scissors"],
                skill_level=0,
                materials=[MaterialQty(material_id="sandpaper_sheet", qty=2), MaterialQty(material_id="cardboard_sheet", qty=1)],
                est_hours=1.5,
                tags=["desk", "organizer"],
                source_card_ids=["kb002"],
                quality=0.88,
            ),
            Idea(
                id="idea_3",
                title="Lined Crate Balcony Herb Planter",
                summary="Line the crate with cloth scrap and fill with potting mix for mint or coriander.",
                ladder_level="repurpose",
                tools_needed=["hammer", "sandpaper", "scissors"],
                skill_level=0,
                materials=[MaterialQty(material_id="cloth_scrap", qty=1), MaterialQty(material_id="soil_potting_kg", qty=2), MaterialQty(material_id="seeds_pack", qty=1)],
                est_hours=1.5,
                tags=["plants", "balcony"],
                source_card_ids=["kb004"],
                quality=0.86,
            ),
            Idea(
                id="idea_4",
                title="Open Pantry Vegetable Crate Basket",
                summary="Wipe and reuse the intact crate as a breathable onion and potato kitchen basket.",
                ladder_level="reuse",
                tools_needed=["sandpaper"],
                skill_level=0,
                materials=[MaterialQty(material_id="sandpaper_sheet", qty=1)],
                est_hours=0.5,
                tags=["kitchen", "reuse"],
                source_card_ids=["kb001"],
                quality=0.82,
            ),
            Idea(
                id="idea_5",
                title="Wall-Mounted Crate Spice Shelf",
                summary="Add a middle shelf and mount the crate on L-brackets for spice jars.",
                ladder_level="upcycle",
                tools_needed=["drill", "screwdriver", "sandpaper", "saw"],
                skill_level=2,
                materials=[MaterialQty(material_id="l_bracket_pair", qty=1), MaterialQty(material_id="screws_pack", qty=1)],
                est_hours=3.5,
                tags=["spice rack", "shelf"],
                source_card_ids=["kb003"],
                quality=0.84,
            ),
            Idea(
                id="idea_6",
                title="USB LED Bedside Crate Lamp",
                summary="Attach wire mesh and a 5V USB LED strip inside the crate for soft reading light.",
                ladder_level="upcycle",
                tools_needed=["sandpaper", "scissors", "glue_gun"],
                skill_level=1,
                materials=[MaterialQty(material_id="led_strip_m", qty=1), MaterialQty(material_id="metal_mesh_piece", qty=1)],
                est_hours=2.0,
                tags=["lamp", "bedroom"],
                source_card_ids=["kb050"],
                quality=0.83,
            ),
            Idea(
                id="idea_7",
                title="Painted Crate Shoe Cubby",
                summary="Reinforce joints, prime, and paint the crate for compact entryway slipper storage.",
                ladder_level="upcycle",
                tools_needed=["hammer", "sandpaper", "paintbrush"],
                skill_level=1,
                materials=[MaterialQty(material_id="paint_acrylic_small", qty=1), MaterialQty(material_id="brush_set_small", qty=1)],
                est_hours=2.0,
                tags=["entryway", "shoes"],
                source_card_ids=["kb001"],
                quality=0.8,
            ),
            Idea(
                id="idea_8",
                title="Vertical Crate Magazine Display",
                summary="Stand the repaired crate upright on cork pads to hold tall textbooks and magazines.",
                ladder_level="reuse",
                tools_needed=["hammer", "sandpaper"],
                skill_level=0,
                materials=[MaterialQty(material_id="cork_sheet", qty=1), MaterialQty(material_id="nails_pack", qty=1)],
                est_hours=1.0,
                tags=["books", "study"],
                source_card_ids=["kb002"],
                quality=0.81,
            ),
        ]
        return schema.model_validate({"ideas": [m.model_dump() for m in mock_ideas]})

    if schema.__name__ == "ProfileDelta":
        msg_line = ""
        for line in prompt.splitlines():
            if line.lower().startswith("user message:"):
                msg_line = line.split(":", 1)[1].strip().lower()
                break
        forbid_tools: list[str] = []
        add_prefs: list[str] = []
        reply = "Got it — I updated your preferences and re-ranked your ideas."
        if "glue" in msg_line:
            forbid_tools.append("glue_gun")
            add_prefs.append("no glue")
            reply = "No problem — I avoided ideas that need a glue gun and re-ranked your options."
        else:
            for tool_name in ("drill", "saw", "cutter", "scissors", "hammer", "screwdriver", "paintbrush", "pliers"):
                if tool_name in msg_line and any(neg in msg_line for neg in ("no ", "don't have", "dont have", "without")):
                    forbid_tools.append(tool_name)
                    reply = f"Got it — I excluded ideas that need a {tool_name} and re-ranked your options."
        return schema.model_validate(
            {
                "budget_multiplier": None,
                "set_budget": None,
                "forbid_tools": forbid_tools,
                "add_tools": [],
                "add_preferences": add_prefs,
                "skill_override": None,
                "time_hours": None,
                "safety_context": None,
                "reply": reply,
            }
        )

    # Generic fallback for wrapper or custom schemas in mock mode.
    data: dict[str, Any] = {}
    for name, field_info in schema.model_fields.items():
        data[name] = _mock_value(field_info.annotation, name)
    return schema.model_validate(data)


def _mock_value(annotation: Any, field_name: str) -> Any:
    """Build a plausible wooden-crate value for an arbitrary Pydantic field."""
    origin = get_origin(annotation)
    args = get_args(annotation)

    if origin is Literal and args:
        return args[0]
    if origin is list and args:
        return [_mock_value(args[0], field_name)]
    if origin is dict:
        return {}
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return _mock_wooden_crate(annotation).model_dump()
    if annotation is str:
        return f"wooden crate {field_name}"
    if annotation is int:
        return 1
    if annotation is float:
        return 0.5
    if annotation is bool:
        return True
    if args:
        # Handles Optional / Union types by picking the first non-None option.
        non_none = [a for a in args if a is not type(None)]
        if non_none:
            return _mock_value(non_none[0], field_name)
    return None


def _mock_embed_one(text: str, dim: int = 64) -> list[float]:
    """Create a deterministic 64-dim pseudo-embedding from text hashes."""
    raw: list[float] = []
    counter = 0
    while len(raw) < dim:
        digest = hashlib.sha256(f"{counter}:{text}".encode("utf-8")).digest()
        for byte in digest:
            if len(raw) >= dim:
                break
            raw.append((byte / 127.5) - 1.0)
        counter += 1

    norm = math.sqrt(sum(v * v for v in raw)) or 1.0
    return [round(v / norm, 6) for v in raw]


def generate_json(
    prompt: str,
    schema: type[T],
    image_bytes: bytes | None = None,
    mime: str = "image/jpeg",
    agent: str = "",
    temperature: float | None = None,
) -> T:
    """Call Gemini with a JSON schema and validate the output into a Pydantic model."""
    start = time.perf_counter()
    if settings.MOCK_LLM:
        result = _mock_wooden_crate(schema, prompt=prompt)
        latency_ms = (time.perf_counter() - start) * 1000.0
        logger.info(
            "llm_call agent=%s model=mock latency_ms=%.1f status=ok",
            agent or "unknown",
            latency_ms,
        )
        db.log_llm_call(
            agent=agent or "unknown",
            model="mock",
            latency_ms=latency_ms,
            ok=True,
        )
        return result

    client = _get_client()
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=schema,
        temperature=temperature,
    )
    contents: Any = (
        [prompt, types.Part.from_bytes(data=image_bytes, mime_type=mime)]
        if image_bytes is not None
        else prompt
    )

    response = _call_with_retry(
        lambda: client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=contents,
            config=config,
        ),
        agent=agent,
        model=settings.GEMINI_MODEL,
    )
    raw_text = (response.text or "").strip()

    try:
        return schema.model_validate_json(raw_text)
    except (ValidationError, ValueError) as first_err:
        # Retry once by sending the validation error back so the model can fix the JSON.
        repair_prompt = (
            f"{prompt}\n\n"
            f"Your previous JSON output failed schema validation:\n{first_err}\n\n"
            f"Previous output:\n{raw_text}\n\n"
            "Return valid JSON matching the required schema."
        )
        repair_contents: Any = (
            [repair_prompt, types.Part.from_bytes(data=image_bytes, mime_type=mime)]
            if image_bytes is not None
            else repair_prompt
        )
        retry_resp = _call_with_retry(
            lambda: client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=repair_contents,
                config=config,
            ),
            agent=f"{agent}_repair" if agent else "json_repair",
            model=settings.GEMINI_MODEL,
        )
        retry_text = (retry_resp.text or "").strip()
        try:
            return schema.model_validate_json(retry_text)
        except (ValidationError, ValueError) as second_err:
            raise ValueError(
                f"Gemini JSON output failed validation for {schema.__name__} after retry: {second_err}"
            ) from second_err


def generate_text(prompt: str, agent: str = "") -> str:
    """Call Gemini to generate a plain text response."""
    start = time.perf_counter()
    if settings.MOCK_LLM:
        latency_ms = (time.perf_counter() - start) * 1000.0
        logger.info(
            "llm_call agent=%s model=mock latency_ms=%.1f status=ok",
            agent or "unknown",
            latency_ms,
        )
        db.log_llm_call(
            agent=agent or "unknown",
            model="mock",
            latency_ms=latency_ms,
            ok=True,
        )
        return "Hello from SecondLife AI mock mode! Ready to upcycle your wooden crate."

    client = _get_client()
    response = _call_with_retry(
        lambda: client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt,
        ),
        agent=agent,
        model=settings.GEMINI_MODEL,
    )
    return (response.text or "").strip()


def embed(texts: list[str], agent: str = "embed") -> list[list[float]]:
    """Return embedding vectors for a list of strings using EMBED_MODEL."""
    if not texts:
        return []

    start = time.perf_counter()
    if settings.MOCK_LLM:
        vectors = [_mock_embed_one(text) for text in texts]
        latency_ms = (time.perf_counter() - start) * 1000.0
        logger.info(
            "llm_call agent=%s model=mock latency_ms=%.1f status=ok",
            agent,
            latency_ms,
        )
        db.log_llm_call(
            agent=agent or "embed",
            model="mock",
            latency_ms=latency_ms,
            ok=True,
        )
        return vectors

    client = _get_client()
    response = _call_with_retry(
        lambda: client.models.embed_content(
            model=settings.EMBED_MODEL,
            contents=texts,
        ),
        agent=agent,
        model=settings.EMBED_MODEL,
    )
    if not response.embeddings:
        return []
    return [list(item.values or []) for item in response.embeddings]
