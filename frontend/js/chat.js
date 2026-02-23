/* chat.js – Chatbot send/receive, history management */

(function () {
  "use strict";

  const messagesEl = document.getElementById("chat-messages");
  const form = document.getElementById("chat-form");
  const textInput = document.getElementById("chat-text");
  const projectInput = document.getElementById("project-id");

  // Conversation history for multi-turn context
  let chatHistory = [];

  function renderMarkdown(text) {
    if (typeof marked !== "undefined" && typeof DOMPurify !== "undefined") {
      return DOMPurify.sanitize(marked.parse(text));
    }
    // Fallback: escape HTML and preserve whitespace
    const escaped = text
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
    return escaped;
  }

  function addBubble(text, cls) {
    const el = document.createElement("div");
    el.className = "chat-bubble " + cls;
    if (cls === "chat-bubble--agent") {
      el.innerHTML = renderMarkdown(text);
    } else {
      el.textContent = text;
    }
    messagesEl.appendChild(el);
    messagesEl.scrollTop = messagesEl.scrollHeight;
    return el;
  }

  async function sendMessage(query) {
    if (!query.trim()) return;

    // User bubble
    addBubble(query, "chat-bubble--user");
    chatHistory.push({ role: "user", content: query });

    // Loading indicator
    const loadingEl = addBubble("Thinking...", "chat-bubble--loading");

    const pid = projectInput.value || "249";

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query: query,
          project_id: pid,
          history: chatHistory.slice(0, -1), // exclude current query (already in messages)
        }),
      });

      loadingEl.remove();

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Unknown error" }));
        addBubble("Error: " + (err.detail || res.statusText), "chat-bubble--error");
        return;
      }

      const data = await res.json();
      const responseText = (data.response && data.response.text) || "No response.";

      addBubble(responseText, "chat-bubble--agent");
      chatHistory.push({ role: "assistant", content: responseText });
    } catch (err) {
      loadingEl.remove();
      addBubble("Network error: " + err.message, "chat-bubble--error");
    }
  }

  // ---- Events ----
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    const query = textInput.value;
    textInput.value = "";
    sendMessage(query);
  });
})();
