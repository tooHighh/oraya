/* Explicit browser speech only. No OCR, storage, voice downloads, or microphone. */
"use strict";
class OrayaSpeech {
  constructor({read, stop, repeat, status, answer, history, source}) {
    this.buttons = {read, stop, repeat, answer, history}; this.status = status; this.source = source;
    this.synth = window.speechSynthesis;
    this.supported = !!this.synth && typeof window.SpeechSynthesisUtterance === "function";
    this.text = ""; this.answerText = ""; this.answerIsHistory = false; this.answerIsVisual = false; this.historyText = ""; this.activeSource = "ocr"; this.state = "idle"; this.generation = 0;
    this.job = null; this.attempted = false; this.allowed = false;
    this.cancellationFailed = false; this.inputBusy = false;
    read.addEventListener("click", () => { if (read.getAttribute("aria-disabled") !== "true") this.play(false); });
    repeat.addEventListener("click", () => { if (repeat.getAttribute("aria-disabled") !== "true") this.play(true); });
    stop.addEventListener("click", () => { if (stop.getAttribute("aria-disabled") !== "true") this.cancel(); });
    answer?.addEventListener("click", () => { if (answer.getAttribute("aria-disabled") !== "true") this.play(false, "answer"); });
    history?.addEventListener("click", () => { if (history.getAttribute("aria-disabled") !== "true") this.play(false, "history"); });
    this.voiceChanged = () => this.refresh();
    if (this.supported) this.synth.addEventListener("voiceschanged", this.voiceChanged);
    this.refresh();
  }

  // Keep every character, including punctuation/whitespace and HTML-like text.
  // Bound utterances for engines with long-input limits; never split a surrogate pair.
  static chunks(text, limit = 200) {
    const characters = Array.from(text), chunks = [];
    for (let start = 0; start < characters.length;) {
      let end = Math.min(start + limit, characters.length);
      if (end < characters.length) {
        for (let split = end; split > start + limit / 2; split--) {
          if (/\s/u.test(characters[split - 1])) { end = split; break; }
        }
      }
      chunks.push(characters.slice(start, end).join("")); start = end;
    }
    return chunks;
  }

  voices() {
    try { return this.supported ? this.synth.getVoices() : []; }
    catch { return []; }
  }
  voice() {
    const voices=this.voices().filter(v=>typeof v.lang==='string' && v.lang.toLowerCase().split(/[-_]/u)[0]===L.lang);
    return voices.find(v=>v.lang.toLowerCase()===L.locale.toLowerCase()) || voices[0] || null;
  }
  say(message) {
    this.status.dataset.state = this.state;
    if (this.status.textContent !== message) this.status.textContent = message;
  }
  controls() {
    const ready = this.supported && !this.inputBusy && !this.cancellationFailed && !!this.voice();
    this.buttons.read.setAttribute("aria-disabled", String(!ready || !this.allowed || !this.text.trim() || ["speaking","checking"].includes(this.state)));
    this.buttons.answer?.setAttribute("aria-disabled", String(!ready || (!this.allowed && !this.answerIsHistory) || !this.answerText.trim() || ["speaking","checking"].includes(this.state)));
    this.buttons.history?.setAttribute("aria-disabled", String(!ready || !this.historyText.trim() || ["speaking","checking"].includes(this.state)));
    const repeatedText = this.activeSource === "history" ? this.historyText : this.activeSource === "answer" ? this.answerText : this.text;
    this.buttons.repeat.setAttribute("aria-disabled", String(!ready || (this.activeSource!=="history" && !(this.activeSource==="answer" && this.answerIsHistory) && !this.allowed) || !repeatedText.trim() || !this.attempted || this.state==="checking"));
    this.buttons.stop.setAttribute("aria-disabled", String(!["speaking","checking"].includes(this.state)));
  }
  refresh() {
    if (!this.supported) {
      this.state = "error";
      this.say(L.t("s_5c724c5ea7"));
    } else if (this.state !== "speaking" && this.state !== "error") {
      if (!this.voices().length) this.say(L.t("s_049f49589e"));
      else if (!this.voice()) this.say(L.t('no_matching_voice'));
      else if (this.state === 'stopped') this.say(L.t("s_d0cd3b61d5"));
      else if (this.state === 'completed') this.say(L.t("s_f2f30da147"));
      else if (this.state === "idle") this.say(this.allowed && this.text.trim()
        ? L.t("s_920afa9385")
        : this.allowed && this.answerText.trim()
          ? (this.answerIsHistory?L.t("s_2aa7c73870"):L.t("s_387c48f033"))
          : this.historyText.trim() ? L.t("s_df1e5fa894")
          : L.t("s_d5a0660491"));
    }
    this.controls();
  }
  cancel(announce = true) {
    // Invalidate callbacks BEFORE cancel(), which may synchronously dispatch them.
    const active = this.job;
    ++this.generation; this.job = null;
    if (active) clearTimeout(active.timer);
    if ((active || this.cancellationFailed) && this.supported) {
      try { this.synth.cancel(); this.cancellationFailed = false; }
      catch {
        this.cancellationFailed = true;
        this.state = "error";
        this.say(L.t("s_e74ff9a7fc"));
        this.controls(); return false;
      }
    }
    if (active) {
      this.state = "stopped";
      if (announce) this.say(L.t("s_d0cd3b61d5"));
    }
    this.controls(); return true;
  }
  clear() {
    const cancelled = this.cancel(false);
    this.text = ""; this.answerText = ""; this.activeSource = "ocr"; this.allowed = false; this.attempted = false;
    if (this.source) this.source.textContent = L.t("s_b373c4bf6f");
    if (cancelled) { this.state = "idle"; this.refresh(); }
    else this.controls();
  }
  setResult(text) {
    this.clear();
    this.text = text; this.allowed = !!text.trim();
    if (this.source) this.source.textContent = L.t("s_4a73f56476");
    this.refresh(); // Never starts speech, even when voices arrive asynchronously.
  }
  setAnswer(text, {recalled=false,visual=false} = {}) {
    this.answerIsVisual=visual;
    this.answerIsHistory=recalled;
    this.answerText = text;
    // Clearing an answer also invalidates a prior answer Repeat target.
    if (!text && this.activeSource === "answer") {
      this.cancel(false); this.attempted = false; this.activeSource = "ocr";
      if (this.source) this.source.textContent = this.text.trim() ? L.t("s_4a73f56476") : L.t("s_b373c4bf6f");
    }
    if (text.trim()) this.allowed = true;
    else if (!this.text.trim()) this.allowed = false;
    this.refresh();
  }
  setHistory(text) {
    this.historyText=text;
    if (!text && this.activeSource==="history") {
      this.cancel(false);this.attempted=false;this.activeSource="ocr";
      if(this.source)this.source.textContent=L.t("s_9ce66eda68");
    }
    this.controls();
  }
  cameraStopped() {
    this.cancel(); this.allowed = false; this.controls();
  }
  fail(job, message) {
    if (this.job !== job || job.generation !== this.generation) return;
    if (!this.cancel(false)) return;
    this.state = "error"; this.say(message); this.controls();
  }
  setInputBusy(busy) { this.inputBusy = busy; this.controls(); }
  play(restart, source = null, verified = false) {
    if (this.inputBusy) return;
    source = source || (restart ? this.activeSource : "ocr");
    const text = source === "history" ? this.historyText : source === "answer" ? this.answerText : this.text;
    if ((source!=="history" && !(source==="answer" && this.answerIsHistory) && !this.allowed) || !text.trim() || !this.supported) return;
    if (this.state === 'checking' || (this.state === "speaking" && !restart)) return;
    if (!this.voice()) { this.refresh(); return; }
    if (!this.cancel(false)) return;
    this.activeSource = source;
    if(!verified){
      const check=this.verifyPlayback?.(source);
      if(check){
        const pending={generation:this.generation,timer:null};this.job=pending;this.state='checking';
        this.say(L.t("s_20d8ce66b0"));this.controls();
        Promise.resolve(check).then(()=>{
          if(this.job!==pending || this.generation!==pending.generation)return;
          this.job=null;this.state='idle';this.play(restart,source,true);
        }).catch(()=>{
          if(this.job!==pending || this.generation!==pending.generation)return;
          this.job=null;this.state='error';this.say(L.t("s_4781c33b20"));this.controls();
        });return;
      }
    }
    if (this.source) this.source.textContent = source === "history" ? L.t("s_74f7527823") : source === "answer" ? (this.answerIsHistory?L.t("s_c12051aa17"):this.answerIsVisual?L.t("s_c2237ad1e4"):L.t("s_088cc3951f")) : L.t("s_4a73f56476");
    const job = {voice:this.voice(), language:L.locale, generation: this.generation, chunks: OrayaSpeech.chunks(text), index: 0, timer: null, utterance: null};
    this.job = job; this.attempted = true; this.state = "speaking";
    this.say(L.t("s_a0af78ff5f")); this.controls();
    this.next(job);
  }
  next(job) {
    if (this.job !== job || job.generation !== this.generation) return;
    if (job.index === job.chunks.length) {
      this.job = null; this.state = "completed";
      this.say(L.t("s_f2f30da147")); this.controls(); return;
    }
    try {
      const utterance = new SpeechSynthesisUtterance(job.chunks[job.index++]);
      utterance.voice=job.voice; utterance.lang=job.language;
      job.utterance = utterance; // Retain it until callbacks finish.
      const current = () => this.job === job && job.generation === this.generation && job.utterance === utterance;
      const watchdog = seconds => {
        clearTimeout(job.timer);
        job.timer = setTimeout(() => { if (current()) this.fail(job,
          L.t("s_0a5454dba8")); }, seconds * 1000);
      };
      utterance.onstart = () => {
        if (!current()) return;
        this.say(L.t("s_22d3726b15"));
        watchdog(Math.max(30, utterance.text.length * 0.4));
      };
      utterance.onend = () => {
        if (!current()) return;
        clearTimeout(job.timer); job.utterance = null; this.next(job);
      };
      utterance.onerror = event => {
        if (!current()) return;
        const message = event.error === "not-allowed"
          ? L.t("s_a8ff343663")
          : event.error === "network"
            ? L.t("s_79bbad7a05")
            : L.t("s_168f628b8d");
        this.fail(job, message);
      };
      watchdog(15);
      // Use any available voice matching the selected language; no voice is downloaded.
      this.synth.speak(utterance);
    } catch {
      this.fail(job, L.t("s_d4d7eb45df"));
    }
  }
  dispose() {
    this.cancel(false); this.allowed = false; this.controls();
    if (this.supported) this.synth.removeEventListener("voiceschanged", this.voiceChanged);
  }
}
