(() => {
  const statusEl = document.getElementById("status");
  const box = document.getElementById("input-box");
  const btnBackspace = document.getElementById("btn-backspace");
  const btnClear = document.getElementById("btn-clear");
  const btnSend = document.getElementById("btn-send");
  const modeLiveBtn = document.getElementById("mode-live");
  const modeSendBtn = document.getElementById("mode-send");
  const keyButtons = document.querySelectorAll("[data-key]");

  const params = new URLSearchParams(window.location.search);
  const token = params.get("token") || "";
  const clientId =
    typeof crypto !== "undefined" && crypto.randomUUID
      ? crypto.randomUUID()
      : Math.random().toString(36).slice(2);

  const RETRY_DELAY_MS = 2000;
  const CURSOR_MOVING_KEYS = new Set(["enter", "left", "right", "up", "down"]);
  const JP_KANA_RE = /[\u3040-\u309F\u30A0-\u30FF]/;

  let mode = "live";
  let sent = "";
  let seq = 0;
  let inFlight = false;
  let authFailed = false;
  let isJapaneseComposing = false;
  let retryTimer = null;
  const queue = [];

  function setStatus(message, isError = false) {
    statusEl.textContent = message;
    statusEl.classList.toggle("error", isError);
  }

  function nextSeq() {
    seq += 1;
    return seq;
  }

  function computeDiff(oldStr, newStr) {
    const oldChars = Array.from(oldStr);
    const newChars = Array.from(newStr);
    let common = 0;
    const limit = Math.min(oldChars.length, newChars.length);
    while (common < limit && oldChars[common] === newChars[common]) {
      common += 1;
    }
    return {
      back: oldChars.length - common,
      text: newChars.slice(common).join(""),
    };
  }

  function enqueueCurrentDiff() {
    if (authFailed || !token || mode !== "live") {
      return;
    }
    const target = box.value;
    const { back, text } = computeDiff(sent, target);
    if (back === 0 && text === "") {
      return;
    }
    sent = target;
    queue.push({
      endpoint: "/api/type",
      payload: { client: clientId, seq: nextSeq(), back, text },
    });
    processQueue();
  }

  function sendBoxText() {
    if (authFailed || !token || box.value.length === 0) {
      return;
    }
    const text = box.value;
    box.value = "";
    sent = "";
    queue.push({
      endpoint: "/api/type",
      payload: { client: clientId, seq: nextSeq(), back: 0, text },
    });
    processQueue();
  }

  function enqueueKey(key) {
    if (authFailed || !token) {
      return;
    }
    if (mode === "live") {
      enqueueCurrentDiff();
    }
    queue.push({
      endpoint: "/api/key",
      payload: { client: clientId, seq: nextSeq(), key },
    });
    if (CURSOR_MOVING_KEYS.has(key)) {
      box.value = "";
      sent = "";
    }
    processQueue();
  }

  function setMode(nextMode) {
    if (mode === nextMode) {
      return;
    }
    if (nextMode === "send") {
      enqueueCurrentDiff();
      if (box.value === sent) {
        box.value = "";
      }
      sent = "";
    } else {
      sent = "";
      if (box.value.length > 0) {
        enqueueCurrentDiff();
      }
    }
    mode = nextMode;
    isJapaneseComposing = false;
    modeLiveBtn.classList.toggle("active", mode === "live");
    modeSendBtn.classList.toggle("active", mode === "send");
    btnSend.classList.toggle("hidden", mode !== "send");
  }

  function scheduleRetry() {
    if (retryTimer !== null || authFailed || queue.length === 0) {
      return;
    }
    retryTimer = window.setTimeout(() => {
      retryTimer = null;
      processQueue();
    }, RETRY_DELAY_MS);
  }

  async function processQueue() {
    if (inFlight || authFailed || !token || queue.length === 0) {
      return;
    }

    if (retryTimer !== null) {
      window.clearTimeout(retryTimer);
      retryTimer = null;
    }

    inFlight = true;
    try {
      while (queue.length > 0 && !authFailed) {
        const item = queue[0];
        let res;
        try {
          res = await fetch(item.endpoint, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-Token": token,
            },
            body: JSON.stringify(item.payload),
          });
        } catch (_err) {
          setStatus("Not connected. Check the PC app.", true);
          scheduleRetry();
          break;
        }

        if (res.status === 204) {
          queue.shift();
          setStatus("Connected", false);
        } else if (res.status === 403) {
          authFailed = true;
          queue.length = 0;
          setStatus("Scan the new QR code on your PC.", true);
          break;
        } else {
          setStatus("Not connected. Check the PC app.", true);
          scheduleRetry();
          break;
        }
      }
    } finally {
      inFlight = false;
    }
  }

  function preventKeyboardClose(el, handler) {
    el.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      handler();
    });
  }

  if (!token) {
    setStatus("Missing token. Open the URL from your PC.", true);
    box.disabled = true;
  } else {
    setStatus("Connected", false);
  }

  box.addEventListener("compositionstart", () => {
    isJapaneseComposing = false;
  });

  box.addEventListener("compositionupdate", (e) => {
    if (JP_KANA_RE.test(e.data || "")) {
      isJapaneseComposing = true;
    }
  });

  box.addEventListener("compositionend", () => {
    isJapaneseComposing = false;
    if (mode === "live") {
      enqueueCurrentDiff();
    }
  });

  box.addEventListener("input", () => {
    if (mode === "live" && !isJapaneseComposing) {
      enqueueCurrentDiff();
    }
  });

  preventKeyboardClose(modeLiveBtn, () => setMode("live"));
  preventKeyboardClose(modeSendBtn, () => setMode("send"));
  preventKeyboardClose(btnSend, () => sendBoxText());

  keyButtons.forEach((btn) => {
    const key = btn.dataset.key;
    preventKeyboardClose(btn, () => {
      enqueueKey(key);
    });
  });

  preventKeyboardClose(btnBackspace, () => {
    if (box.value.length > 0) {
      const chars = Array.from(box.value);
      chars.pop();
      box.value = chars.join("");
      if (mode === "live") {
        enqueueCurrentDiff();
      }
    } else {
      enqueueKey("backspace");
    }
  });

  preventKeyboardClose(btnClear, () => {
    box.value = "";
    sent = "";
  });
})();
