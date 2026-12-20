// State Management
const state = {
  sessionId: null,
  isLoading: false,
  theme: localStorage.getItem("theme") || "light",
  systemStatus: null,
};

// Relative API base URL works across localhost, Docker, and reverse proxies
const API_BASE_URL = "/api/v1";

// Initialize
document.addEventListener("DOMContentLoaded", () => {
  initTheme();
  initEventListeners();
  checkSystemStatus();
  autoResizeTextarea();
});

// Theme Management
function initTheme() {
  document.documentElement.setAttribute("data-theme", state.theme);
  updateThemeIcon();
}

function toggleTheme() {
  state.theme = state.theme === "light" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", state.theme);
  localStorage.setItem("theme", state.theme);
  updateThemeIcon();
}

function updateThemeIcon() {
  const themeIcon = document.getElementById("themeIcon");
  if (themeIcon) {
    themeIcon.textContent = state.theme === "light" ? "dark_mode" : "light_mode";
  }
}

// Event Listeners
function initEventListeners() {
  const messageInput = document.getElementById("messageInput");
  const sendBtn = document.getElementById("sendBtn");
  const themeToggle = document.getElementById("themeToggle");
  const newChatBtn = document.getElementById("newChatBtn");

  messageInput.addEventListener("keydown", handleKeyDown);
  messageInput.addEventListener("input", autoResizeTextarea);
  sendBtn.addEventListener("click", sendMessage);
  themeToggle.addEventListener("click", toggleTheme);

  if (newChatBtn) {
    newChatBtn.addEventListener("click", startNewConversation);
  }
}

function startNewConversation() {
  state.sessionId = null;
  const chatArea = document.getElementById("chatArea");
  chatArea.innerHTML = `
    <div class="message bot">
      <div class="message-avatar">
        <span class="material-icons">smart_toy</span>
      </div>
      <div class="message-content">
        <div>Hello! I'm your <strong>AI Insurance Assistant</strong>.</div>
        <br />
        <div>I can help you with:</div>
        <div>• Life, Health, Auto, and Home Insurance questions</div>
        <div>• Filing claims and understanding policy terms</div>
        <div>• Personalized insurance plan recommendations</div>
        <br />
        <div>How can I help you today?</div>
      </div>
    </div>
  `;
  showToast("Started a new conversation", "info", "add_comment");
}

function handleKeyDown(event) {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    sendMessage();
  }
}

function autoResizeTextarea() {
  const textarea = document.getElementById("messageInput");
  textarea.style.height = "auto";
  textarea.style.height = Math.min(textarea.scrollHeight, 128) + "px";
}

// System Status
async function checkSystemStatus() {
  try {
    const response = await fetch(`${API_BASE_URL}/health`);
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    const data = await response.json();
    state.systemStatus = data;
    updateStatusUI(data);
  } catch (error) {
    console.error("Status check failed:", error);
    updateStatusUI(null);
  }
}

function updateStatusUI(status) {
  const indicator = document.getElementById("statusIndicator");
  const content = document.getElementById("statusContent");

  if (!status) {
    indicator.classList.add("offline");
    content.innerHTML = `
      <div class="status-item">
        <span>Status</span>
        <span class="status-badge offline">Offline</span>
      </div>
    `;
    return;
  }

  indicator.classList.remove("offline");

  const providers = status.available_providers || {};
  const providerList = Object.entries(providers)
    .map(
      ([name, available]) => `
      <div class="status-item">
        <span>${escapeHtml(name.charAt(0).toUpperCase() + name.slice(1))}</span>
        <span class="status-badge ${available ? "online" : "offline"}">
          ${available ? "✓ Available" : "✗ Unavailable"}
        </span>
      </div>
    `
    )
    .join("");

  content.innerHTML = `
    <div class="status-item">
      <span>Status</span>
      <span class="status-badge online">Online</span>
    </div>
    <div class="status-item">
      <span>Version</span>
      <span>${escapeHtml(String(status.version || "N/A"))}</span>
    </div>
    <div class="status-item">
      <span>Active Provider</span>
      <span>${escapeHtml(String(status.model_provider || "N/A"))}</span>
    </div>
    ${
      status.active_model
        ? `<div class="status-item">
      <span>Active Model</span>
      <span>${escapeHtml(String(status.active_model))}</span>
    </div>`
        : ""
    }
    ${providerList}
  `;
}

// Chat Functions
function sendQuickQuestion(question) {
  document.getElementById("messageInput").value = question;
  sendMessage();
}

async function sendMessage() {
  const input = document.getElementById("messageInput");
  const message = input.value.trim();

  if (!message || state.isLoading) return;

  state.isLoading = true;
  updateSendButton(true);

  addMessage("user", message);
  input.value = "";
  autoResizeTextarea();

  const typingId = addTypingIndicator();

  try {
    const response = await fetch(`${API_BASE_URL}/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        message: message,
        session_id: state.sessionId,
      }),
    });

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}: ${response.statusText}`);
    }

    const data = await response.json();

    if (data.session_id && !state.sessionId) {
      state.sessionId = data.session_id;
    }

    removeTypingIndicator(typingId);

    const metadata = {
      provider: data.provider || "N/A",
      model: data.model || "N/A",
    };
    addMessage("bot", data.response, metadata);
  } catch (error) {
    console.error("Chat error:", error);
    removeTypingIndicator(typingId);

    addMessage(
      "bot",
      "I'm having trouble connecting to the backend service. Please ensure the server is running and try again.",
      { provider: "error", model: "N/A" }
    );

    showToast(
      "Failed to send message. Please check your connection.",
      "error"
    );
  } finally {
    state.isLoading = false;
    updateSendButton(false);
  }
}

function addMessage(type, content, metadata = null) {
  const chatArea = document.getElementById("chatArea");
  const messageDiv = document.createElement("div");
  messageDiv.className = `message ${type}`;

  const avatar = document.createElement("div");
  avatar.className = "message-avatar";
  const avatarIcon = document.createElement("span");
  avatarIcon.className = "material-icons";
  avatarIcon.textContent = type === "user" ? "account_circle" : "smart_toy";
  avatar.appendChild(avatarIcon);

  const contentDiv = document.createElement("div");
  contentDiv.className = "message-content";

  const textDiv = document.createElement("div");
  if (type === "user") {
    textDiv.textContent = content;
    textDiv.style.whiteSpace = "pre-wrap";
  } else {
    textDiv.innerHTML = formatMessageContent(content);
  }
  contentDiv.appendChild(textDiv);

  if (type === "bot" && metadata) {
    const metadataDiv = document.createElement("div");
    metadataDiv.className = "message-metadata";
    metadataDiv.innerHTML = `
      <div class="metadata-item">
        <span>Provider:</span>
        <span>${escapeHtml(String(metadata.provider))}</span>
      </div>
      <div class="metadata-item">
        <span>Model:</span>
        <span>${escapeHtml(String(metadata.model))}</span>
      </div>
    `;
    contentDiv.appendChild(metadataDiv);
  }

  messageDiv.appendChild(avatar);
  messageDiv.appendChild(contentDiv);
  chatArea.appendChild(messageDiv);

  chatArea.scrollTo({
    top: chatArea.scrollHeight,
    behavior: "smooth",
  });
}

function addTypingIndicator() {
  const chatArea = document.getElementById("chatArea");
  const messageDiv = document.createElement("div");
  messageDiv.className = "message bot";
  messageDiv.id = "typing-indicator";

  const avatar = document.createElement("div");
  avatar.className = "message-avatar";
  const avatarIcon = document.createElement("span");
  avatarIcon.className = "material-icons";
  avatarIcon.textContent = "smart_toy";
  avatar.appendChild(avatarIcon);

  const contentDiv = document.createElement("div");
  contentDiv.className = "message-content";
  contentDiv.innerHTML = `
    <div class="typing-indicator">
      <div class="typing-dot"></div>
      <div class="typing-dot"></div>
      <div class="typing-dot"></div>
    </div>
  `;

  messageDiv.appendChild(avatar);
  messageDiv.appendChild(contentDiv);
  chatArea.appendChild(messageDiv);

  chatArea.scrollTo({
    top: chatArea.scrollHeight,
    behavior: "smooth",
  });

  return "typing-indicator";
}

function removeTypingIndicator(id) {
  const indicator = document.getElementById(id);
  if (indicator) {
    indicator.remove();
  }
}

function updateSendButton(loading) {
  const sendBtn = document.getElementById("sendBtn");
  const btnText = document.getElementById("sendBtnText");

  sendBtn.disabled = loading;

  if (loading) {
    btnText.innerHTML = '<div class="spinner"></div>';
  } else {
    const icon = document.createElement("span");
    icon.className = "material-icons";
    icon.textContent = "send";
    btnText.innerHTML = "";
    btnText.appendChild(icon);
  }
}

// Toast Notifications
function showToast(message, type = "info", icon = null) {
  const container = document.getElementById("toastContainer");
  const toast = document.createElement("div");
  toast.className = `toast ${type}`;

  const icons = {
    success: "check_circle",
    error: "error",
    warning: "warning",
    info: "info",
  };

  const toastIcon = icon || icons[type] || icons.info;

  const iconSpan = document.createElement("span");
  iconSpan.className = "material-icons toast-icon";
  iconSpan.textContent = toastIcon;

  const contentDiv = document.createElement("div");
  contentDiv.className = "toast-content";

  const titleDiv = document.createElement("div");
  titleDiv.className = "toast-title";
  titleDiv.textContent = type.charAt(0).toUpperCase() + type.slice(1);

  const messageDiv = document.createElement("div");
  messageDiv.className = "toast-message";
  messageDiv.textContent = message;

  contentDiv.appendChild(titleDiv);
  contentDiv.appendChild(messageDiv);

  const closeBtn = document.createElement("button");
  closeBtn.className = "toast-close";
  closeBtn.onclick = () => toast.remove();
  const closeIcon = document.createElement("span");
  closeIcon.className = "material-icons";
  closeIcon.textContent = "close";
  closeBtn.appendChild(closeIcon);

  toast.appendChild(iconSpan);
  toast.appendChild(contentDiv);
  toast.appendChild(closeBtn);

  container.appendChild(toast);

  setTimeout(() => {
    toast.style.animation = "toastSlideIn 0.3s reverse";
    setTimeout(() => toast.remove(), 300);
  }, 5000);
}

// Utility Functions
function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

function formatMessageContent(content) {
  if (typeof marked !== "undefined") {
    marked.setOptions({
      breaks: true,
      gfm: true,
      headerIds: false,
      mangle: false,
    });

    let html = marked.parse(content);

    if (typeof DOMPurify !== "undefined") {
      html = DOMPurify.sanitize(html, {
        ALLOWED_TAGS: [
          "p", "br", "strong", "em", "u", "code", "pre",
          "ul", "ol", "li", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6",
          "a", "table", "thead", "tbody", "tr", "th", "td",
          "div", "span",
        ],
        ALLOWED_ATTR: ["href", "class", "style"],
      });
    }

    return html;
  }

  let formatted = escapeHtml(content);
  formatted = formatted.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  formatted = formatted.replace(/\*([^*]+)\*/g, "<em>$1</em>");
  formatted = formatted.replace(/`([^`]+)`/g, "<code>$1</code>");
  formatted = formatted.replace(/\n/g, "<br>");
  return formatted;
}

// Periodic status check
setInterval(checkSystemStatus, 30000);
