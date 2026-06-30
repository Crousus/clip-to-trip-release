import Alpine from "alpinejs";
import "./style.css";

Alpine.data("labeller", () => ({
  video: null,
  state: null,
  // Per-place verdicts/notes the user sets in this session. Authoritative
  // store is the server-returned `video.places[i].existing_verdict` after
  // each refresh; this map only holds optimistic in-flight edits and the
  // current draft of the note field.
  pendingNotes: {},   // {place_id: note string before save}
  focusedIdx: 0,      // which place's pin is shown on the shared map
  missingCount: null, // input mirror; saved on change/blur
  usingLocal: false,  // false → YouTube iframe; true → <video> from SeaweedFS
  loading: true,
  toast: "",
  _toastTimer: null,
  scope: "all",
  datasetOrder: ["korea", "italy", "switzerland", "seoul", "rome", "zurich"],

  async init() {
    try {
      const saved = localStorage.getItem("labeller.scope");
      if (saved && (saved === "all" || this.datasetOrder.includes(saved))) {
        this.scope = saved;
      }
      await this.refreshState();
      const start = this.scopedNextIndex();
      if (start === null) {
        this.loading = false;
        return;
      }
      await this.loadVideo(start);
    } catch (e) {
      this.loading = false;
      this.flash(`init failed: ${e.message}`);
      console.error(e);
    }
  },

  async refreshState() {
    const r = await fetch("/api/state");
    if (!r.ok) throw new Error(`/api/state HTTP ${r.status}`);
    this.state = await r.json();
  },

  scopedIndices() {
    if (this.scope === "all") {
      const total = this.state?.videos_total ?? 0;
      return Array.from({ length: total }, (_, i) => i);
    }
    return this.state?.datasets[this.scope]?.video_indices ?? [];
  },

  scopedNextIndex() {
    if (this.scope === "all") return this.state?.next_video_index ?? null;
    return this.state?.datasets[this.scope]?.next_video_index ?? null;
  },

  isAtScopeStart() {
    const idxs = this.scopedIndices();
    return idxs.length === 0 || this.video?.index === idxs[0];
  },

  isAtScopeEnd() {
    const idxs = this.scopedIndices();
    return idxs.length === 0 || this.video?.index === idxs[idxs.length - 1];
  },

  async setScope(key) {
    this.scope = key;
    localStorage.setItem("labeller.scope", key);
    await this.refreshState();
    const next = this.scopedNextIndex();
    if (next === null) {
      this.video = null;
      this.flash(key === "all" ? "all videos done" : `${key} fully done`);
      this.loading = false;
      return;
    }
    await this.loadVideo(next);
  },

  async loadVideo(idx) {
    this.loading = true;
    try {
      const r = await fetch(`/api/video/${idx}`);
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      this.video = await r.json();
      this.pendingNotes = {};
      // Seed notes from server for the input fields.
      for (const p of this.video.places) {
        this.pendingNotes[p._id] = p.existing_note || "";
      }
      this.missingCount = this.video.missing_count;
      this.usingLocal = false;   // reset to YouTube on each video load
      // Focus the first SAMPLED place by default (it's the one that matters).
      const firstSampled = this.video.places.findIndex((p) => p.sampled);
      this.focusedIdx = firstSampled >= 0 ? firstSampled : 0;
    } catch (e) {
      this.flash(`load failed: ${e.message}`);
      console.error(e);
    } finally {
      this.loading = false;
    }
  },

  focusedPlace() {
    return this.video?.places?.[this.focusedIdx] ?? null;
  },

  placeVerdict(placeId) {
    const p = this.video?.places?.find((x) => x._id === placeId);
    return p?.existing_verdict ?? null;
  },

  placeNote(placeId) {
    if (placeId in this.pendingNotes) return this.pendingNotes[placeId];
    const p = this.video?.places?.find((x) => x._id === placeId);
    return p?.existing_note ?? "";
  },

  setPlaceNote(placeId, value) {
    this.pendingNotes[placeId] = value;
  },

  async submitPlace(place, verdict) {
    if (!place) return;
    const note = this.placeNote(place._id);
    try {
      const r = await fetch("/api/verdict", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          dataset: this.video.dataset,
          _id: place._id,
          verdict,
          note: note || "",
        }),
      });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const body = await r.json();
      this.state = body.state;
      // Update the place's existing_verdict in-place so the UI reflects it
      // without a full re-fetch of the video.
      const idx = this.video.places.findIndex((p) => p._id === place._id);
      if (idx >= 0) {
        this.video.places[idx].existing_verdict = verdict;
        this.video.places[idx].existing_note = note;
      }
      // Recompute video.done locally based on every sampled place having a verdict.
      this.video.done = this.video.places
        .filter((p) => p.sampled)
        .every((p) => p.existing_verdict);
    } catch (e) {
      this.flash(`save failed for ${place.main_subject || place._id}: ${e.message}`);
      console.error(e);
    }
  },

  async bulkVerdict(verdict) {
    if (!this.video) return;
    // Apply to every place displayed (sampled + non-sampled). Skip places
    // that already carry the same verdict to avoid no-op writes.
    const places = this.video.places.filter((p) => p.existing_verdict !== verdict);
    if (places.length === 0) {
      this.flash(`already all ${verdict}`);
      return;
    }
    for (const p of places) {
      await this.submitPlace(p, verdict);
    }
    this.flash(`${places.length} → ${verdict}`);
  },

  async saveVideoMeta() {
    if (!this.video) return;
    try {
      const r = await fetch("/api/video-meta", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          dataset: this.video.dataset,
          video_id: this.video.video_id,
          missing_count: this.missingCount === "" || this.missingCount == null
            ? null
            : Number(this.missingCount),
          note: "",
        }),
      });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const body = await r.json();
      this.state = body.state;
      this.flash(`missing: ${this.missingCount ?? "—"}`);
    } catch (e) {
      this.flash(`saving missing failed: ${e.message}`);
      console.error(e);
    }
  },

  async nav(delta) {
    if (!this.video) return;
    await this.refreshState();
    const idxs = this.scopedIndices();
    const pos = idxs.indexOf(this.video.index);
    let targetPos;
    if (pos === -1) {
      targetPos = delta > 0
        ? idxs.findIndex((i) => i > this.video.index)
        : idxs.findLastIndex((i) => i < this.video.index);
    } else {
      targetPos = pos + delta;
    }
    if (targetPos < 0 || targetPos >= idxs.length) return;
    await this.loadVideo(idxs[targetPos]);
  },

  async jumpToNext() {
    await this.refreshState();
    const next = this.scopedNextIndex();
    if (next === null) {
      this.video = null;
      this.flash(this.scope === "all" ? "all videos done" : `${this.scope} fully done`);
      return;
    }
    await this.loadVideo(next);
  },

  onKey(ev) {
    const tag = (ev.target?.tagName || "").toLowerCase();
    const inField = tag === "input" || tag === "textarea";
    if (inField && ev.key !== "Escape") return;

    switch (ev.key) {
      case "1": this.bulkVerdict("correct"); break;
      case "2": this.bulkVerdict("wrong"); break;
      case "3": this.bulkVerdict("unsure"); break;
      case "4": this.bulkVerdict("partial"); break;
      case "b": case "B": this.nav(-1); break;
      case "f": case "F": this.nav(1); break;
      case "j": case "J": this.jumpToNext(); break;
      case "m": case "M":
        ev.preventDefault();
        this.$refs.missingInput?.focus();
        this.$refs.missingInput?.select();
        break;
      case "l": case "L": this.usingLocal = !this.usingLocal; break;
      case "ArrowDown":
        ev.preventDefault();
        this.focusedIdx = Math.min((this.video?.places?.length ?? 1) - 1, this.focusedIdx + 1);
        break;
      case "ArrowUp":
        ev.preventDefault();
        this.focusedIdx = Math.max(0, this.focusedIdx - 1);
        break;
      default: return;
    }
  },

  flash(msg) {
    this.toast = msg;
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => { this.toast = ""; }, 1800);
  },
}));

window.Alpine = Alpine;
Alpine.start();
