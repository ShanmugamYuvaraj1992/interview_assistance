const PROFILE_KEY = "interview_profile";
const API_KEY_STORAGE = "gemini_api_key";
const LAYOUT_KEY = "interview_layout";
const TELEPROMPTER_KEY = "teleprompter_on";
const ANSWER_SPEED_KEY = "answer_speed_mode";

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const IS_COPILOT_POPUP = new URLSearchParams(window.location.search).get("mode") === "copilot";

let recognition = null;
let micTarget = null;
let isListening = false;
let wantsListen = false;
let sessionTranscript = "";
let micPermissionGranted = false;
let cachedAnswerText = "";
let teleprompterLines = [];
let teleprompterIndex = 0;
let spaceHeld = false;
let copilotPopup = null;

function apiBaseUrl() {
  // Dev: static server on 5500, API on 8001. Production: Flask serves UI + API on same origin.
  if (window.location.port === "5500") {
    const host = window.location.hostname || "localhost";
    return `http://${host}:8001`;
  }
  return window.location.origin;
}

function getApiKey() {
  const el = document.getElementById("apiKey");
  if (el) return el.value.trim();
  return localStorage.getItem(API_KEY_STORAGE) || "";
}

function defaultProfile() {
  return {
    profileName: "",
    currentRole: "",
    targetRole: "",
    company: "",
    yearsExperience: "",
    manualSkills: "",
    jd: "",
    style: { tone: "confident", detailLevel: "balanced", opener: "", avoidPhrases: "" },
    resume: { skills: [], projects: [], summary: "", gapsNote: "" },
    projectClarifications: "",
    research: { topics: [], focusAreas: [], notes: "", manualQuestions: "", cachedAt: null },
  };
}

function readFormProfile() {
  const saved = loadProfile();
  const get = (id) => {
    const el = document.getElementById(id);
    return el ? el.value.trim() : saved[id] || "";
  };
  return {
    ...saved,
    profileName: get("profileName"),
    currentRole: get("currentRole"),
    targetRole: get("targetRole"),
    company: get("company"),
    yearsExperience: get("yearsExperience"),
    manualSkills: get("manualSkills"),
    projectClarifications: get("projectClarifications"),
    jd: get("jd"),
    style: {
      tone: document.getElementById("tone")?.value || saved.style?.tone || "confident",
      detailLevel: document.getElementById("detailLevel")?.value || saved.style?.detailLevel || "balanced",
      opener: get("opener"),
      avoidPhrases: get("avoidPhrases"),
    },
    research: {
      ...saved.research,
      manualQuestions: get("manualQuestions"),
    },
  };
}

function fillForm(profile) {
  const set = (id, v) => {
    const el = document.getElementById(id);
    if (el) el.value = v || "";
  };
  set("profileName", profile.profileName);
  set("currentRole", profile.currentRole);
  set("targetRole", profile.targetRole);
  set("company", profile.company);
  set("yearsExperience", profile.yearsExperience);
  set("manualSkills", profile.manualSkills);
  set("projectClarifications", profile.projectClarifications);
  set("jd", profile.jd);
  set("tone", profile.style?.tone || "confident");
  set("detailLevel", profile.style?.detailLevel || "balanced");
  set("opener", profile.style?.opener);
  set("avoidPhrases", profile.style?.avoidPhrases);
  set("manualQuestions", profile.research?.manualQuestions);
  renderResumeSummary(profile.resume);
  renderTopics(profile);
}

function loadProfile() {
  try {
    const raw = localStorage.getItem(PROFILE_KEY);
    if (!raw) return defaultProfile();
    return { ...defaultProfile(), ...JSON.parse(raw) };
  } catch {
    return defaultProfile();
  }
}

function saveProfile() {
  const profile = readFormProfile();
  localStorage.setItem(PROFILE_KEY, JSON.stringify(profile));
  if (document.getElementById("setupStatusText")) setSetupStatus("Profile saved", "ready");
}

function exportProfile() {
  const blob = new Blob([JSON.stringify(readFormProfile(), null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "interview_assistance-profile.json";
  a.click();
}

function importProfile() {
  const input = document.createElement("input");
  input.type = "file";
  input.accept = ".json";
  input.onchange = () => {
    const file = input.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const profile = { ...defaultProfile(), ...JSON.parse(reader.result) };
        localStorage.setItem(PROFILE_KEY, JSON.stringify(profile));
        fillForm(profile);
        setSetupStatus("Profile imported", "ready");
      } catch {
        setSetupStatus("Invalid JSON file", "error");
      }
    };
    reader.readAsText(file);
  };
  input.click();
}

function saveApiKey() {
  const key = getApiKey();
  if (!key) return;
  localStorage.setItem(API_KEY_STORAGE, key);
  setSetupStatus("API key saved", "ready");
}

function setSetupStatus(msg, type) {
  const text = document.getElementById("setupStatusText");
  const pill = document.getElementById("setupStatus");
  if (!text) return;
  text.textContent = msg;
  if (pill) pill.className = "status-pill " + type;
}

function setPracticeStatus(msg, type) {
  const text = document.getElementById("practiceStatusText");
  const pill = document.getElementById("practiceStatus");
  if (!text) return;
  text.textContent = msg;
  if (pill) pill.className = "status-pill " + type;
}

function getResponseEl() {
  return document.getElementById("response");
}

function setAnswerText(text) {
  cachedAnswerText = text;
  const el = getResponseEl();
  const focus = document.getElementById("responseFocus");
  if (el) el.textContent = text;
  if (focus) focus.textContent = text;
  updateChipPreview(text);
  if (document.getElementById("teleprompter")?.hidden === false) {
    buildTeleprompter(text);
  }
  syncPopupAnswer(text);
}

function updateChipPreview(text) {
  const chip = document.getElementById("chipPreview");
  if (!chip) return;
  const line = (text || "").replace(/\s+/g, " ").trim();
  chip.textContent = line ? line.slice(0, 60) + (line.length > 60 ? "…" : "") : "";
}

function renderResumeSummary(resume) {
  const el = document.getElementById("resumeSummary");
  if (!el) return;
  if (!resume?.summary && !(resume?.skills?.length)) {
    el.textContent = "";
    return;
  }
  const skills = (resume.skills || []).slice(0, 8).join(", ");
  el.textContent = `${resume.summary || ""} Skills: ${skills}${resume.gapsNote ? " · " + resume.gapsNote : ""}`;
}

function renderTopics(profile) {
  const list = document.getElementById("topicList");
  const notes = document.getElementById("researchNotes");
  if (!list) return;
  list.innerHTML = "";
  const topics = [...(profile.research?.topics || [])];
  const manual = (profile.research?.manualQuestions || "").split("\n").map((s) => s.trim()).filter(Boolean);
  manual.forEach((q) => { if (!topics.includes(q)) topics.push(q); });

  if (!topics.length) {
    list.innerHTML = "<li style='cursor:default;color:var(--muted)'>Fetch or paste questions in Setup</li>";
    if (notes) notes.textContent = "";
    return;
  }

  topics.forEach((t) => {
    const li = document.createElement("li");
    li.textContent = t;
    li.onclick = () => {
      document.getElementById("question").value = t;
      switchTab("practice");
    };
    list.appendChild(li);
  });
  if (notes) notes.textContent = profile.research?.notes || "";
}

async function analyzeResume() {
  const key = getApiKey();
  if (!key) { setSetupStatus("Add API key first", "error"); return; }
  const file = document.getElementById("resumeFile").files[0];
  if (!file) { setSetupStatus("Choose a PDF resume", "error"); return; }

  setSetupStatus("Analyzing resume…", "busy");
  const fd = new FormData();
  fd.append("apiKey", key);
  fd.append("targetRole", document.getElementById("targetRole").value.trim());
  fd.append("resume", file);

  try {
    const res = await fetch(`${apiBaseUrl()}/analyze-resume`, { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Resume analysis failed");

    const profile = readFormProfile();
    profile.resume = {
      skills: data.skills || [],
      projects: data.projects || [],
      summary: data.summary || "",
      gapsNote: data.gapsNote || "",
    };
    localStorage.setItem(PROFILE_KEY, JSON.stringify(profile));
    renderResumeSummary(profile.resume);
    setSetupStatus(data.truncated ? "Resume analyzed (truncated)" : "Resume analyzed", "ready");
  } catch (e) {
    setSetupStatus(e.message, "error");
  }
}

async function fetchResearch(useSearch = false) {
  const key = getApiKey();
  if (!key) { setSetupStatus("Add API key first", "error"); return; }
  saveProfile();
  const profile = loadProfile();

  if (!profile.company || !profile.targetRole) {
    setSetupStatus("Enter company and target role", "error");
    return;
  }

  setSetupStatus(useSearch ? "Researching with web search…" : "Fetching likely questions…", "busy");
  try {
    const res = await fetch(`${apiBaseUrl()}/research-role`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ apiKey: key, profile, useSearch }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Research failed");

    profile.research = {
      ...profile.research,
      topics: data.topics || [],
      focusAreas: data.focusAreas || [],
      notes: data.notes || "",
      cachedAt: data.cachedAt,
      source: data.source || "gemini",
    };
    localStorage.setItem(PROFILE_KEY, JSON.stringify(profile));
    fillForm(profile);
    setSetupStatus(
      data.source === "offline_fallback"
        ? "Offline list (Gemini busy) — retry later"
        : "Likely questions updated",
      "ready"
    );
  } catch (e) {
    setSetupStatus(e.message, "error");
  }
}

function isFastMode() {
  const el = document.getElementById("answerSpeed");
  if (el) return el.value === "fast";
  return (localStorage.getItem(ANSWER_SPEED_KEY) || "fast") === "fast";
}

function saveAnswerSpeed() {
  const el = document.getElementById("answerSpeed");
  if (el) localStorage.setItem(ANSWER_SPEED_KEY, el.value);
}

function applyMetaLine(meta) {
  const metaLine = document.getElementById("metaLine");
  if (!metaLine) return;
  if (meta?.targetSeconds || meta?.questionType) {
    metaLine.textContent = `~${meta.targetSeconds || "?"} sec · ${(meta.questionType || "").replace(/_/g, " ")}`;
    metaLine.hidden = false;
  }
}

async function generateAnswerNonStream(key, question, thoughts, profile, startMs) {
  const responseEl = getResponseEl();
  const metaLine = document.getElementById("metaLine");
  const res = await fetch(`${apiBaseUrl()}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      apiKey: key,
      userMsg: question,
      userThoughts: thoughts,
      profile,
      qualityMode: true,
      fastMode: false,
    }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `Error ${res.status}`);

  if (responseEl) responseEl.classList.remove("loading");
  setAnswerText(data.answer || "No answer");
  applyMetaLine(data.meta);
  const elapsed = ((performance.now() - startMs) / 1000).toFixed(1);
  resetQuestionCapture();
  setPracticeStatus(`Answer ready in ${elapsed}s`, "ready");
}

async function generateAnswerStream(key, question, thoughts, profile, startMs) {
  const responseEl = getResponseEl();
  const metaLine = document.getElementById("metaLine");
  if (metaLine) metaLine.hidden = true;

  const res = await fetch(`${apiBaseUrl()}/ask/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      apiKey: key,
      userMsg: question,
      userThoughts: thoughts,
      profile,
      fastMode: true,
    }),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.error || `Error ${res.status}`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let fullText = "";
  let firstChunk = true;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() || "";

    for (const part of parts) {
      const line = part.trim();
      if (!line.startsWith("data:")) continue;
      let payload;
      try {
        payload = JSON.parse(line.slice(5).trim());
      } catch {
        continue;
      }

      if (payload.type === "error") {
        throw new Error(payload.error || "Stream failed");
      }
      if (payload.type === "chunk" && payload.text) {
        if (firstChunk) {
          firstChunk = false;
          if (responseEl) responseEl.classList.remove("loading");
          setAnswerText("");
        }
        fullText += payload.text;
        setAnswerText(fullText);
        const el = getResponseEl();
        if (el) el.scrollTop = el.scrollHeight;
      }
      if (payload.type === "done") {
        if (payload.answer) fullText = payload.answer;
        setAnswerText(fullText);
        applyMetaLine(payload.meta);
      }
    }
  }

  if (!fullText.trim()) {
    throw new Error("Empty stream response");
  }

  const elapsed = ((performance.now() - startMs) / 1000).toFixed(1);
  resetQuestionCapture();
  setPracticeStatus(`Answer in ${elapsed}s — ready for next question`, "ready");
}

async function generateAnswer() {
  stopMic();
  const key = getApiKey();
  const question = document.getElementById("question")?.value.trim();
  const thoughts = document.getElementById("thoughts")?.value.trim() || "";
  const responseEl = getResponseEl();
  const metaLine = document.getElementById("metaLine");

  if (!key) { setPracticeStatus("Add API key in Setup", "error"); return; }
  if (!question) { setPracticeStatus("Enter a question", "error"); return; }

  saveProfile();
  const profile = loadProfile();
  const startMs = performance.now();

  setAnswerText("Generating…");
  if (responseEl) responseEl.classList.add("loading");
  if (metaLine) metaLine.hidden = true;
  expandCopilot();
  setPracticeStatus("Calling Gemini…", "busy");

  try {
    if (isFastMode()) {
      try {
        await generateAnswerStream(key, question, thoughts, profile, startMs);
      } catch (streamErr) {
        console.warn("Stream failed, falling back:", streamErr);
        setPracticeStatus("Retrying without stream…", "busy");
        await generateAnswerNonStream(key, question, thoughts, profile, startMs);
      }
    } else {
      await generateAnswerNonStream(key, question, thoughts, profile, startMs);
    }
  } catch (e) {
    if (responseEl) responseEl.classList.remove("loading");
    const hint = /fetch|network/i.test(e.message) ? " — run: python backend.py" : "";
    setAnswerText("Error: " + e.message + hint);
    setPracticeStatus("Failed", "error");
  }
}

/** Clear question field and speech buffers so the next interviewer question starts fresh. */
function resetQuestionCapture() {
  wantsListen = false;
  spaceHeld = false;
  sessionTranscript = "";
  micTarget = null;

  if (recognition) {
    try {
      recognition.abort();
    } catch (_) {
      try {
        recognition.stop();
      } catch (_e) { /* ignore */ }
    }
    isListening = false;
  }

  const q = document.getElementById("question");
  if (q) q.value = "";

  updateLiveTranscript("question", "", "");
  updateMicButtons();
}

function clearPractice() {
  resetQuestionCapture();
  const t = document.getElementById("thoughts");
  if (t) t.value = "";
  updateLiveTranscript("thoughts", "", "");
  setAnswerText("");
  const metaLine = document.getElementById("metaLine");
  if (metaLine) metaLine.hidden = true;
}

function switchTab(name) {
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.tab === name);
  });
  document.querySelectorAll(".panel").forEach((p) => {
    p.classList.toggle("active", p.id === `panel-${name}`);
  });
  if (name === "topics") renderTopics(loadProfile());
}

document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

/* --- Copilot / stealth UI --- */

function panicHideToggle() {
  document.body.classList.toggle("copilot-hidden");
  const hidden = document.body.classList.contains("copilot-hidden");
  setPracticeStatus(hidden ? "Copilot hidden (Esc to show)" : "Copilot visible", hidden ? "ready" : "ready");
}

function minimizeCopilot() {
  document.body.classList.add("copilot-minimized");
}

function expandCopilot() {
  document.body.classList.remove("copilot-minimized");
  document.body.classList.remove("copilot-hidden");
}

function toggleLayout() {
  const isFocus = document.body.classList.toggle("layout-focus");
  localStorage.setItem(LAYOUT_KEY, isFocus ? "focus" : "copilot");
  const btn = document.getElementById("layoutToggle");
  if (btn) btn.textContent = isFocus ? "Layout: Focus" : "Layout: Copilot";
}

function toggleLargeText() {
  getResponseEl()?.classList.toggle("large-text");
}

function buildTeleprompter(text) {
  teleprompterLines = (text || "")
    .split(/(?<=[.!?])\s+/)
    .map((s) => s.trim())
    .filter(Boolean);
  if (!teleprompterLines.length) teleprompterLines = [text || ""];
  teleprompterIndex = 0;
  showTeleprompterLine();
}

function showTeleprompterLine() {
  const tp = document.getElementById("teleprompter");
  const resp = getResponseEl();
  if (!tp) return;
  tp.textContent = teleprompterLines[teleprompterIndex] || "";
}

function toggleTeleprompter() {
  const tp = document.getElementById("teleprompter");
  const resp = getResponseEl();
  if (!tp || !resp) return;
  const on = tp.hidden;
  tp.hidden = !on;
  resp.hidden = on;
  localStorage.setItem(TELEPROMPTER_KEY, on ? "1" : "0");
  if (on) buildTeleprompter(cachedAnswerText);
}

function teleprompterNext() {
  if (document.getElementById("teleprompter")?.hidden !== false) return;
  if (teleprompterIndex < teleprompterLines.length - 1) {
    teleprompterIndex++;
    showTeleprompterLine();
  }
}

function teleprompterPrev() {
  if (document.getElementById("teleprompter")?.hidden !== false) return;
  if (teleprompterIndex > 0) {
    teleprompterIndex--;
    showTeleprompterLine();
  }
}

function openCopilotPopup() {
  const url = `${window.location.pathname}?mode=copilot`;
  const features = "width=420,height=720,left=100,top=80";
  if (copilotPopup && !copilotPopup.closed) {
    copilotPopup.focus();
    return;
  }
  copilotPopup = window.open(url, "interviewCopilot", features);
}

function syncPopupAnswer(text) {
  if (copilotPopup && !copilotPopup.closed) {
    copilotPopup.postMessage({ type: "answer", text }, window.location.origin);
  }
}

function initCopilotPopupMode() {
  if (!IS_COPILOT_POPUP) return;
  document.body.classList.add("copilot-only");
  document.body.classList.remove("copilot-minimized");
  switchTab("practice");
  window.addEventListener("message", (e) => {
    if (e.origin !== window.location.origin) return;
    if (e.data?.type === "answer") setAnswerText(e.data.text);
  });
  const key = localStorage.getItem(API_KEY_STORAGE);
  if (key && document.getElementById("apiKey")) document.getElementById("apiKey").value = key;
}

/* --- Speech --- */

function pickBestAlternative(result) {
  let best = result[0].transcript;
  let bestConf = result[0].confidence || 0;
  for (let j = 1; j < result.length; j++) {
    const conf = result[j].confidence || 0;
    if (conf > bestConf) {
      bestConf = conf;
      best = result[j].transcript;
    }
  }
  return best;
}

function updateLiveTranscript(target, interim, finalText) {
  const id = target === "thoughts" ? "liveTranscriptT" : "liveTranscriptQ";
  const el = document.getElementById(id);
  if (!el) return;
  const show = interim || finalText;
  if (show) {
    el.textContent = "Hearing: " + (interim || finalText);
    el.classList.remove("empty");
  } else if (!wantsListen) {
    el.textContent = target === "thoughts"
      ? ""
      : "Click mic or hold Space — speak, click again to stop";
    el.classList.add("empty");
  }
}

function updateSpeechLang() {
  const lang = document.getElementById("speechLang")?.value;
  if (!lang) return;
  localStorage.setItem("speech_lang", lang);
  if (recognition) recognition.lang = lang;
}

async function ensureMicPermission() {
  if (micPermissionGranted) return true;
  if (!navigator.mediaDevices?.getUserMedia) {
    setPracticeStatus("Microphone API not available — use Chrome/Edge", "error");
    return false;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    stream.getTracks().forEach((t) => t.stop());
    micPermissionGranted = true;
    return true;
  } catch (e) {
    setPracticeStatus("Mic permission denied — allow in browser settings", "error");
    return false;
  }
}

function isCallListenMode() {
  return document.getElementById("callListenMode")?.checked === true;
}

function initSpeech() {
  const unsupported = document.getElementById("speechUnsupported");
  if (!SpeechRecognition) {
    if (unsupported) {
      unsupported.hidden = false;
      unsupported.textContent = "Voice needs Chrome or Edge on http://localhost";
    }
    return;
  }
  if (unsupported) unsupported.hidden = true;

  recognition = new SpeechRecognition();
  recognition.interimResults = true;
  recognition.maxAlternatives = 3;
  recognition.lang = localStorage.getItem("speech_lang") || "en-US";

  recognition.onstart = () => {
    isListening = true;
    updateMicButtons();
    setPracticeStatus("Listening…", "busy");
  };

  recognition.onresult = (event) => {
    let interim = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const result = event.results[i];
      const best = pickBestAlternative(result);
      if (result.isFinal) sessionTranscript += best + " ";
      else interim += best;
    }
    const fieldId = micTarget === "thoughts" ? "thoughts" : "question";
    const el = document.getElementById(fieldId);
    const combined = (sessionTranscript + interim).trim();
    if (el) el.value = combined;
    updateLiveTranscript(micTarget, interim, combined);
  };

  recognition.onend = () => {
    isListening = false;
    updateMicButtons();
    updateLiveTranscript(micTarget, "", sessionTranscript.trim());
    if (wantsListen && isCallListenMode()) {
      setTimeout(() => safeStartMic(), 400);
    } else if (wantsListen && spaceHeld) {
      setTimeout(() => safeStartMic(), 200);
    } else {
      wantsListen = false;
      setPracticeStatus("Stopped — review text", "ready");
    }
  };

  recognition.onerror = (e) => {
    console.error("Speech error:", e.error);
    if (e.error === "aborted") return;
    if (e.error === "no-speech") {
      setPracticeStatus("No speech heard — speak closer to mic", "error");
      return;
    }
    if (e.error === "not-allowed") {
      micPermissionGranted = false;
      wantsListen = false;
      setPracticeStatus("Mic blocked — check browser permission", "error");
      return;
    }
    setPracticeStatus("Mic: " + e.error, "error");
  };
}

function updateMicButtons() {
  ["micQuestion", "micThoughts"].forEach((id) => {
    const btn = document.getElementById(id);
    if (!btn) return;
    const target = id === "micQuestion" ? "question" : "thoughts";
    const active = wantsListen && micTarget === target && isListening;
    btn.classList.toggle("listening", active);
  });
}

function applyRecognitionMode() {
  if (!recognition) return;
  const callMode = isCallListenMode();
  recognition.continuous = callMode;
}

async function safeStartMic() {
  if (!recognition || isListening) return;
  applyRecognitionMode();
  try {
    recognition.start();
    isListening = true;
    updateMicButtons();
  } catch (e) {
    if (e.name === "InvalidStateError") {
      try {
        recognition.stop();
      } catch (_) { /* */ }
      setTimeout(() => safeStartMic(), 300);
      return;
    }
    setPracticeStatus("Could not start mic: " + e.message, "error");
    wantsListen = false;
  }
}

async function toggleMic(target) {
  if (!recognition) {
    alert("Use Chrome or Edge on localhost for voice.");
    return;
  }

  if (wantsListen && micTarget === target) {
    wantsListen = false;
    spaceHeld = false;
    try { recognition.stop(); } catch (_) { /* */ }
    return;
  }

  const ok = await ensureMicPermission();
  if (!ok) return;

  micTarget = target;
  const fieldId = target === "thoughts" ? "thoughts" : "question";
  const current = document.getElementById(fieldId)?.value.trim() || "";
  sessionTranscript = current ? current + " " : "";
  wantsListen = true;
  updateSpeechLang();
  await safeStartMic();
}

function stopMic() {
  wantsListen = false;
  spaceHeld = false;
  if (recognition && isListening) {
    try { recognition.stop(); } catch (_) { /* */ }
  }
  updateMicButtons();
}

function initKeyboardShortcuts() {
  document.addEventListener("keydown", (e) => {
    const practiceActive = document.getElementById("panel-practice")?.classList.contains("active");

    if (e.key === "Escape") {
      e.preventDefault();
      panicHideToggle();
      return;
    }

    if ((e.metaKey || e.ctrlKey) && e.shiftKey && e.key.toLowerCase() === "h") {
      e.preventDefault();
      panicHideToggle();
      return;
    }

    if (practiceActive && document.getElementById("teleprompter")?.hidden === false) {
      if (e.key === "ArrowDown") { e.preventDefault(); teleprompterNext(); return; }
      if (e.key === "ArrowUp") { e.preventDefault(); teleprompterPrev(); return; }
    }

    if (practiceActive && e.code === "Space" && !e.repeat && !isInputFocused()) {
      e.preventDefault();
      spaceHeld = true;
      if (!wantsListen) toggleMic("question");
    }
  });

  document.addEventListener("keyup", (e) => {
    if (e.code === "Space" && spaceHeld) {
      spaceHeld = false;
      if (wantsListen && micTarget === "question" && !isCallListenMode()) {
        wantsListen = false;
        try { recognition.stop(); } catch (_) { /* */ }
      }
    }
  });
}

function isInputFocused() {
  const tag = document.activeElement?.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
}

window.onload = () => {
  initCopilotPopupMode();

  const key = localStorage.getItem(API_KEY_STORAGE);
  const apiEl = document.getElementById("apiKey");
  if (key && apiEl) apiEl.value = key;

  const lang = localStorage.getItem("speech_lang");
  const langEl = document.getElementById("speechLang");
  if (lang && langEl) langEl.value = lang;

  const speedEl = document.getElementById("answerSpeed");
  const savedSpeed = localStorage.getItem(ANSWER_SPEED_KEY) || "fast";
  if (speedEl) speedEl.value = savedSpeed;

  if (!IS_COPILOT_POPUP) {
    fillForm(loadProfile());
    const layout = localStorage.getItem(LAYOUT_KEY);
    if (layout === "focus") {
      document.body.classList.add("layout-focus");
      const btn = document.getElementById("layoutToggle");
      if (btn) btn.textContent = "Layout: Focus";
    }
    if (localStorage.getItem(TELEPROMPTER_KEY) === "1") {
      toggleTeleprompter();
    }
  }

  initSpeech();
  initKeyboardShortcuts();
};
