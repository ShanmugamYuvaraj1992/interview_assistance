import json
import os

from flask import Flask, Response, jsonify, request, send_from_directory, stream_with_context
from flask_cors import CORS

from gemini_client import GeminiError, generate, generate_stream, parse_json_response
from llm_config import GEMINI_MODEL_FAST, GEMINI_MODEL_QUALITY
from profile_compact import build_compact, scrub_interview_company_from_answer
from prompts import (
    build_answer_system_prompt,
    build_answer_system_prompt_fast,
    build_answer_user_message,
    infer_meta,
    max_tokens_for_question,
)
from research_service import research_role
from resume_service import analyze_resume

app = Flask(__name__)
CORS(app)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


@app.route("/")
def index():
    return send_from_directory(BASE_DIR, "interview_practice.html")


@app.route("/interview_app.js")
def app_js():
    return send_from_directory(BASE_DIR, "interview_app.js")


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


@app.route("/ask", methods=["POST"])
def ask():
    try:
        data = request.json or {}
        api_key = data.get("apiKey")
        user_msg = data.get("userMsg")
        user_thoughts = data.get("userThoughts") or ""
        profile = data.get("profile") or {}

        if not api_key:
            return jsonify({"error": "API Key missing"}), 400
        if not user_msg:
            return jsonify({"error": "Question missing"}), 400

        compact = build_compact(profile, user_msg)
        system_prompt = build_answer_system_prompt(compact)
        user_text = build_answer_user_message(user_msg, user_thoughts, compact)

        fast_mode = data.get("fastMode") is True
        raw, _ = generate(
            api_key,
            system_instruction=system_prompt,
            user_text=user_text,
            temperature=0.72,
            max_output_tokens=1024,
            json_mode=True,
            model=GEMINI_MODEL_QUALITY,
            max_retries=1 if fast_mode else 3,
            use_fallback=not fast_mode,
        )

        parsed = parse_json_response(raw)
        allow_co = compact.get("mentionCompanyOk")
        company = compact.get("company") or ""
        if parsed and parsed.get("answer"):
            answer = scrub_interview_company_from_answer(
                parsed["answer"].strip(), company, allow_co
            )
            return jsonify({
                "answer": answer,
                "meta": parsed.get("meta") or {},
            })

        return jsonify({
            "answer": scrub_interview_company_from_answer(
                raw.strip(), company, allow_co
            ),
            "meta": {},
        })

    except GeminiError as e:
        return jsonify({"error": str(e)}), e.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def _parse_ask_body(data):
    api_key = data.get("apiKey")
    user_msg = data.get("userMsg")
    user_thoughts = data.get("userThoughts") or ""
    profile = data.get("profile") or {}
    fast_mode = data.get("fastMode", True)
    if data.get("qualityMode") is True:
        fast_mode = False
    return api_key, user_msg, user_thoughts, profile, fast_mode


@app.route("/ask/stream", methods=["POST"])
def ask_stream():
    data = request.json or {}
    api_key, user_msg, user_thoughts, profile, fast_mode = _parse_ask_body(data)

    if not api_key:
        return jsonify({"error": "API Key missing"}), 400
    if not user_msg:
        return jsonify({"error": "Question missing"}), 400

    compact = build_compact(profile, user_msg)
    user_text = build_answer_user_message(user_msg, user_thoughts, compact)

    if fast_mode:
        system_prompt = build_answer_system_prompt_fast(compact, user_msg)
        max_tokens = max_tokens_for_question(user_msg)
        temperature = 0.72
        model = GEMINI_MODEL_FAST
    else:
        system_prompt = build_answer_system_prompt(compact)
        max_tokens = 1024
        temperature = 0.72
        model = GEMINI_MODEL_QUALITY

    def event_stream():
        full = []
        try:
            for chunk in generate_stream(
                api_key,
                system_instruction=system_prompt,
                user_text=user_text,
                temperature=temperature,
                max_output_tokens=max_tokens,
                model=model,
            ):
                full.append(chunk)
                yield f"data: {json.dumps({'type': 'chunk', 'text': chunk})}\n\n"

            answer = scrub_interview_company_from_answer(
                "".join(full).strip(),
                compact.get("company") or "",
                compact.get("mentionCompanyOk"),
            )
            meta = infer_meta(user_msg) if fast_mode else {}
            yield f"data: {json.dumps({'type': 'done', 'answer': answer, 'meta': meta})}\n\n"
        except GeminiError as e:
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

    return Response(
        stream_with_context(event_stream()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.route("/analyze-resume", methods=["POST"])
def analyze_resume_route():
    try:
        api_key = request.form.get("apiKey")
        target_role = request.form.get("targetRole") or ""
        file = request.files.get("resume")

        if not api_key:
            return jsonify({"error": "API Key missing"}), 400
        if not file:
            return jsonify({"error": "Resume file missing"}), 400

        result = analyze_resume(api_key, file.read(), target_role)
        return jsonify(result)

    except GeminiError as e:
        return jsonify({"error": str(e)}), e.status_code
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/research-role", methods=["POST"])
def research_role_route():
    try:
        data = request.json or {}
        api_key = data.get("apiKey")
        profile = data.get("profile") or {}

        if not api_key:
            return jsonify({"error": "API Key missing"}), 400

        use_search = bool(data.get("useSearch"))
        result = research_role(api_key, profile, use_search=use_search)
        return jsonify(result)

    except GeminiError as e:
        return jsonify({"error": str(e)}), e.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8001))
    debug = os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true", "yes")
    app.run(host="0.0.0.0", port=port, debug=debug)
