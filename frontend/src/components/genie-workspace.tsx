"use client";

import { FormEvent, KeyboardEvent, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ApiError,
  api,
  Cart,
  ChatMessage,
  displayError,
  formatRupees,
  Order,
  OrderHistoryItem,
  Preview,
  ToolActivity,
  User,
} from "@/lib/genie-api";

type ConversationSnapshot = {
  messages: Array<{ role: "user" | "assistant"; content: string }>;
  pending_preview: Preview | null;
  requires_second_confirmation: boolean;
};

const CATALOGUE_CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"] as const;

const emptyCart: Cart = {
  id: null,
  version: 0,
  restaurant_id: null,
  restaurant_name: null,
  is_open: null,
  items: [],
  subtotal: 0,
  total: 0,
};

function messageId(): string {
  return globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function asMessage(role: ChatMessage["role"], text: string): ChatMessage {
  return { id: messageId(), role, text, tools: [] };
}

export function GenieWorkspace() {
  const [user, setUser] = useState<User | null>(null);
  const [cart, setCart] = useState<Cart>(emptyCart);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [pendingPreview, setPendingPreview] = useState<Preview | null>(null);
  const [requiresSecondConfirmation, setRequiresSecondConfirmation] = useState(false);
  const [order, setOrder] = useState<Order | null>(null);
  const [orderHistory, setOrderHistory] = useState<OrderHistoryItem[]>([]);
  const [orderHistoryExpanded, setOrderHistoryExpanded] = useState(true);
  const [draft, setDraft] = useState("");
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [diet, setDiet] = useState<User["profile"]["diet"]>("veg");
  const [city, setCity] = useState("Bengaluru");
  const [budget, setBudget] = useState("500");
  const [allergens, setAllergens] = useState("");
  const [address, setAddress] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState("");
  const [streamAnnouncement, setStreamAnnouncement] = useState("");
  const [cartBusy, setCartBusy] = useState<string | null>(null);
  const [showMobileCart, setShowMobileCart] = useState(false);
  const messageList = useRef<HTMLDivElement>(null);
  const sendInFlight = useRef(false);

  const refreshCart = useCallback(async () => {
    const currentCart = await api<Cart>("/api/cart");
    setCart(currentCart);
    return currentCart;
  }, []);

  const refreshOrderHistory = useCallback(async () => {
    const history = await api<OrderHistoryItem[]>("/api/orders?limit=10");
    setOrderHistory(history);
    return history;
  }, []);

  const restoreConversation = useCallback(async (id: string) => {
    try {
      const snapshot = await api<ConversationSnapshot>(`/api/chat/${id}`);
      setConversationId(id);
      setMessages(snapshot.messages.map((item) => asMessage(item.role, item.content)));
      setPendingPreview(snapshot.pending_preview);
      setRequiresSecondConfirmation(snapshot.requires_second_confirmation);
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 404)) throw error;
      window.sessionStorage.removeItem("twiggy-conversation-id");
    }
  }, []);

  useEffect(() => {
    let active = true;
    async function loadSession() {
      try {
        const currentUser = await api<User>("/api/me");
        if (!active) return;
        setUser(currentUser);
        await refreshCart();
        await refreshOrderHistory();
        const savedConversation = window.sessionStorage.getItem("twiggy-conversation-id");
        if (savedConversation) await restoreConversation(savedConversation);
      } catch (error) {
        if (active && !(error instanceof ApiError && error.status === 401)) {
          setNotice(displayError(error));
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadSession();
    return () => {
      active = false;
    };
  }, [refreshCart, refreshOrderHistory, restoreConversation]);

  useEffect(() => {
    const target = messageList.current;
    if (!target) return;
    target.scrollTop = target.scrollHeight;
  }, [messages.length]);

  function updateMessage(id: string, update: (message: ChatMessage) => ChatMessage) {
    setMessages((current) => current.map((message) => (message.id === id ? update(message) : message)));
  }

  async function submitAuth(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice("");
    setStreamAnnouncement("");
    try {
      const path = authMode === "login" ? "/api/auth/login" : "/api/auth/register";
      const payload =
        authMode === "login"
          ? { email: authEmail, password: authPassword }
          : {
              email: authEmail,
              password: authPassword,
              diet,
              city,
              budget: Number(budget),
              allergens: allergens
                .split(",")
                .map((value) => value.trim().toLowerCase())
                .filter(Boolean),
              initial_address: address.trim()
                ? { label: "Home", address_text: address.trim(), city, is_default: true }
                : null,
            };
      const result = await api<{ user: User }>(path, { method: "POST", body: JSON.stringify(payload) });
      setUser(result.user);
      setOrderHistory([]);
      setMessages([]);
      setConversationId(null);
      setPendingPreview(null);
      setRequiresSecondConfirmation(false);
      window.sessionStorage.removeItem("twiggy-conversation-id");
      await refreshCart();
      await refreshOrderHistory();
    } catch (error) {
      setNotice(displayError(error));
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    setBusy(true);
    setNotice("");
    try {
      await api<void>("/api/auth/logout", { method: "POST" });
      setUser(null);
      setCart(emptyCart);
      setMessages([]);
      setConversationId(null);
      setPendingPreview(null);
      setRequiresSecondConfirmation(false);
      setOrder(null);
      setOrderHistory([]);
      window.sessionStorage.removeItem("twiggy-conversation-id");
    } catch (error) {
      setNotice(displayError(error));
    } finally {
      setBusy(false);
    }
  }

  async function sendMessage(value = draft) {
    const text = value.trim();
    if (!text || sendInFlight.current || busy || !user) return;
    sendInFlight.current = true;
    setDraft("");
    setNotice("");
    setPendingPreview(null);
    setRequiresSecondConfirmation(false);
    setOrder(null);
    setBusy(true);
    setStreamAnnouncement("Genie is preparing a reply.");
    const userMessage = asMessage("user", text);
    const assistantMessage = asMessage("assistant", "");
    setMessages((current) => [...current, userMessage, assistantMessage]);
    let activeConversation = conversationId;
    let assistantText = "";

    try {
      const response = await fetch("/api/chat/stream", {
        method: "POST",
        credentials: "same-origin",
        cache: "no-store",
        headers: { "content-type": "application/json", accept: "text/event-stream" },
        body: JSON.stringify({ conversation_id: conversationId, message: text }),
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => null);
        throw new ApiError(payload?.error?.message ?? payload?.detail?.message ?? "Genie could not start this turn.", response.status);
      }
      if (!response.body) throw new Error("The chat stream was empty.");

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let tools: ToolActivity[] = [];

      const processFrame = (frame: string) => {
        let eventName = "message";
        const dataLines: string[] = [];
        for (const line of frame.split(/\r?\n/)) {
          if (line.startsWith("event: ")) eventName = line.slice(7);
          else if (line.startsWith("data: ")) dataLines.push(line.slice(6));
        }
        if (!dataLines.length) return;
        let data: Record<string, unknown>;
        try {
          data = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
        } catch {
          setNotice("Genie sent an unreadable stream update. The saved conversation is still available.");
          return;
        }

        if (eventName === "conversation" && typeof data.conversation_id === "string") {
          activeConversation = data.conversation_id;
          setConversationId(activeConversation);
          window.sessionStorage.setItem("twiggy-conversation-id", activeConversation);
        } else if (eventName === "tool_started" && typeof data.name === "string") {
          tools = [...tools, { name: data.name, status: "running" }];
          setStreamAnnouncement(`Running ${data.name.replaceAll("_", " ")}.`);
          updateMessage(assistantMessage.id, (message) => ({ ...message, tools: [...tools] }));
        } else if (eventName === "tool_finished" && typeof data.name === "string") {
          const index = tools.findLastIndex((tool) => tool.name === data.name && tool.status === "running");
          if (index >= 0) {
            setStreamAnnouncement(`${data.name.replaceAll("_", " ")} ${data.error ? "failed" : "finished"}.`);
            tools = tools.map((tool, toolIndex) =>
              toolIndex === index
                ? {
                    ...tool,
                    status: data.error ? "error" : "complete",
                    ...(typeof data.error === "string" ? { error: data.error } : {}),
                    ...(data.summary && typeof data.summary === "object"
                      ? { summary: data.summary as Record<string, unknown> }
                      : {}),
                  }
                : tool,
            );
            updateMessage(assistantMessage.id, (message) => ({ ...message, tools: [...tools] }));
          }
        } else if (eventName === "text_delta" && typeof data.text === "string") {
          assistantText += data.text;
          updateMessage(assistantMessage.id, (message) => ({ ...message, text: assistantText }));
        } else if (eventName === "preview_ready") {
          setPendingPreview(data as unknown as Preview);
          void refreshCart().catch((error) => setNotice(displayError(error)));
        } else if (eventName === "error" && typeof data.message === "string") {
          setNotice(data.message);
        } else if (eventName === "done") {
          setStreamAnnouncement("Genie’s reply is ready.");
        }
      };

      while (true) {
        const { done, value: chunk } = await reader.read();
        if (done) break;
        buffer += decoder.decode(chunk, { stream: true });
        let separator = buffer.search(/\r?\n\r?\n/);
        while (separator !== -1) {
          const frame = buffer.slice(0, separator);
          const delimiter = buffer.slice(separator).match(/^\r?\n\r?\n/)?.[0] ?? "\n\n";
          buffer = buffer.slice(separator + delimiter.length);
          processFrame(frame);
          separator = buffer.search(/\r?\n\r?\n/);
        }
      }
      if (buffer.trim()) processFrame(buffer);

      if (activeConversation) {
        const snapshot = await api<ConversationSnapshot>(`/api/chat/${activeConversation}`);
        setPendingPreview(snapshot.pending_preview);
        setRequiresSecondConfirmation(snapshot.requires_second_confirmation);
      }
      await refreshCart();
    } catch (error) {
      setNotice(displayError(error));
      setStreamAnnouncement("The request did not finish.");
      if (!assistantText) {
        updateMessage(assistantMessage.id, (message) => ({
          ...message,
          text: "I couldn't complete that request. Your cart and order remain under your control.",
        }));
      }
    } finally {
      sendInFlight.current = false;
      setBusy(false);
    }
  }

  async function changeQuantity(item: Cart["items"][number], quantity: number) {
    setCartBusy(item.dish_id);
    setNotice("");
    try {
      const updated =
        quantity <= 0
          ? await api<Cart>(`/api/cart/items/${encodeURIComponent(item.dish_id)}`, { method: "DELETE" })
          : await api<Cart>(`/api/cart/items/${encodeURIComponent(item.dish_id)}`, {
              method: "PATCH",
              body: JSON.stringify({ quantity }),
            });
      setCart(updated);
      setPendingPreview(null);
      setRequiresSecondConfirmation(false);
    } catch (error) {
      setNotice(displayError(error));
    } finally {
      setCartBusy(null);
    }
  }

  async function confirmOrder(secondStep = false) {
    if (!conversationId || busy) return;
    setBusy(true);
    setNotice("");
    try {
      const result = await api<{ status: string; total?: string | number; order?: Order }>(
        secondStep ? `/api/chat/${conversationId}/confirm-high-value` : `/api/chat/${conversationId}/confirm`,
        { method: "POST", body: "{}" },
      );
      if (result.status === "additional_confirmation_required") {
        setRequiresSecondConfirmation(true);
        setStreamAnnouncement("A second confirmation is required before placement.");
        setNotice("The total is above ₹2,000. Review the same preview and confirm once more to place it.");
      } else if (result.status === "placed" && result.order) {
        setOrder(result.order);
        setStreamAnnouncement(`Order placed. Status: ${result.order.status.replaceAll("_", " ")}.`);
        setPendingPreview(null);
        setRequiresSecondConfirmation(false);
        await refreshCart();
        await refreshOrderHistory();
      }
    } catch (error) {
      setNotice(displayError(error));
      const snapshot = await api<ConversationSnapshot>(`/api/chat/${conversationId}`).catch(() => null);
      if (snapshot) {
        setPendingPreview(snapshot.pending_preview);
        setRequiresSecondConfirmation(snapshot.requires_second_confirmation);
      }
    } finally {
      setBusy(false);
    }
  }

  async function refreshOrder() {
    if (!order) return;
    try {
      setOrder(await api<Order>(`/api/orders/${order.id}`));
      await refreshOrderHistory();
      setStreamAnnouncement("Order status refreshed.");
    } catch (error) {
      setNotice(displayError(error));
    }
  }

  async function openOrder(orderId: string) {
    setBusy(true);
    setNotice("");
    try {
      setOrder(await api<Order>(`/api/orders/${orderId}`));
      await refreshOrderHistory();
      setShowMobileCart(true);
    } catch (error) {
      setNotice(displayError(error));
    } finally {
      setBusy(false);
    }
  }

  async function cancelOrder() {
    if (!order || !["PLACED", "ACCEPTED"].includes(order.status)) return;
    setBusy(true);
    try {
      setOrder(await api<Order>(`/api/orders/${order.id}/cancel`, { method: "POST", body: "{}" }));
      await refreshOrderHistory();
      setStreamAnnouncement("Order cancellation status updated.");
    } catch (error) {
      setNotice(displayError(error));
    } finally {
      setBusy(false);
    }
  }

  function handleComposerKey(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      void sendMessage();
    }
  }

  if (loading) {
    return (
      <main className="auth-shell">
        <p role="status">Loading your Twiggy account…</p>
      </main>
    );
  }

  if (!user) {
    return (
      <main className="auth-shell">
        <section className="auth-panel" aria-labelledby="auth-title">
          <Link className="wordmark" href="/" aria-label="Twiggy Genie home">
            Twiggy <span>Genie</span>
          </Link>
          <div className="auth-intro">
            <p className="eyebrow">Your food, clearly ordered</p>
            <h1 id="auth-title">{authMode === "login" ? "Welcome back." : "Set up your account."}</h1>
            <p>Sign in to search Twiggy menus, build a cart, and review your order before confirming.</p>
          </div>
          <form className="auth-form" onSubmit={submitAuth}>
            <label>
              Email
              <input
                autoComplete="email"
                type="email"
                value={authEmail}
                onChange={(event) => setAuthEmail(event.target.value)}
                required
              />
            </label>
            <label>
              Password
              <input
                autoComplete={authMode === "login" ? "current-password" : "new-password"}
                type="password"
                minLength={authMode === "register" ? 12 : 1}
                value={authPassword}
                onChange={(event) => setAuthPassword(event.target.value)}
                required
              />
            </label>
            {authMode === "register" && (
              <>
                <div className="form-row">
                  <label>
                    City
                    <select value={city} onChange={(event) => setCity(event.target.value)}>
                      {CATALOGUE_CITIES.map((catalogueCity) => (
                        <option key={catalogueCity} value={catalogueCity}>
                          {catalogueCity}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Diet
                    <select value={diet} onChange={(event) => setDiet(event.target.value as User["profile"]["diet"])}>
                      <option value="veg">Vegetarian</option>
                      <option value="jain">Jain</option>
                      <option value="eggetarian">Eggetarian</option>
                      <option value="nonveg">Non-vegetarian</option>
                    </select>
                  </label>
                </div>
                <label>
                  Dish search budget
                  <input
                    inputMode="decimal"
                    min="0"
                    type="number"
                    value={budget}
                    onChange={(event) => setBudget(event.target.value)}
                    required
                  />
                  <span className="field-note">Used to filter dish suggestions; your order total is shown separately.</span>
                </label>
                <label>
                  Allergens to avoid
                  <input
                    placeholder="For example: peanut, dairy"
                    value={allergens}
                    onChange={(event) => setAllergens(event.target.value)}
                  />
                </label>
                <label>
                  Delivery address <span className="optional">Optional</span>
                  <input
                    autoComplete="street-address"
                    placeholder="Street and building"
                    value={address}
                    onChange={(event) => setAddress(event.target.value)}
                  />
                </label>
              </>
            )}
            {notice && <p className="form-error" role="alert">{notice}</p>}
            <button className="button button-primary auth-submit" disabled={busy} type="submit">
              {busy ? "Please wait…" : authMode === "login" ? "Sign in" : "Create account"}
            </button>
          </form>
          <p className="auth-switch">
            {authMode === "login" ? "New to Twiggy?" : "Already have an account?"}{" "}
            <button
              className="text-button"
              onClick={() => {
                setAuthMode(authMode === "login" ? "register" : "login");
                setNotice("");
              }}
              type="button"
            >
              {authMode === "login" ? "Create an account" : "Sign in"}
            </button>
          </p>
        </section>
      </main>
    );
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <Link className="wordmark" href="/" aria-label="Twiggy Genie home">
          Twiggy <span>Genie</span>
        </Link>
        <div className="account-actions">
          <span className="account-city">{user.profile.city}</span>
          <a className="cart-jump" href="#cart-panel" onClick={() => setShowMobileCart(true)}>
            Cart <span>{cart.items.length}</span> · {formatRupees(cart.total)}
          </a>
          <button className="text-button" disabled={busy} onClick={logout} type="button">Sign out</button>
        </div>
      </header>

      <div className="workspace">
        <section className={`conversation-panel ${showMobileCart ? "mobile-hidden" : ""}`} aria-labelledby="conversation-title">
          <div className="conversation-heading">
            <div>
              <p className="eyebrow">Ordering in {user.profile.city}</p>
              <h1 id="conversation-title">What sounds good?</h1>
            </div>
            <p className="profile-summary">
              {user.profile.diet === "nonveg" ? "Non-vegetarian" : user.profile.diet === "eggetarian" ? "Eggetarian" : user.profile.diet === "jain" ? "Jain" : "Vegetarian"}
              {user.profile.allergens.length > 0 ? ` · Avoiding ${user.profile.allergens.join(", ")}` : ""}
            </p>
          </div>

          {messages.length === 0 ? (
            <div className="conversation-empty">
              <p>Ask for a dish, cuisine, or budget. Genie checks Twiggy’s menu and prices before updating your cart.</p>
              <div className="suggestions" aria-label="Suggested requests">
                <button type="button" onClick={() => void sendMessage(`Find a ${user.profile.diet} dish under ₹${user.profile.budget} in ${user.profile.city}.`)}>
                  Find a dish under {formatRupees(user.profile.budget)}
                </button>
                <button type="button" onClick={() => void sendMessage("Show me the menu at a nearby restaurant.")}>
                  Show a menu
                </button>
                <button type="button" onClick={() => void sendMessage("What’s in my cart?")}>
                  View my cart
                </button>
              </div>
            </div>
          ) : (
            <div className="message-list" aria-label="Conversation" ref={messageList}>
              {messages.map((message) => (
                <article className={`message message-${message.role}`} key={message.id}>
                  <p className="message-role">{message.role === "user" ? "You" : "Genie"}</p>
                  {message.text && <p className="message-text">{message.text}</p>}
                  {message.tools.length > 0 && (
                    <ol className="tool-list" aria-label="Twiggy tool activity">
                      {message.tools.map((tool, index) => (
                        <li className={`tool-item tool-${tool.status}`} key={`${message.id}-${tool.name}-${index}`}>
                          <span className="tool-mark" aria-hidden="true">{tool.status === "running" ? "…" : tool.status === "error" ? "!" : "✓"}</span>
                          <span>{tool.name.replaceAll("_", " ")}</span>
                          {tool.status === "running" && <span className="tool-state">Running</span>}
                          {tool.status === "complete" && tool.summary?.count !== undefined && <span className="tool-state">{String(tool.summary.count)} results</span>}
                          {tool.error && <span className="tool-error">{tool.error}</span>}
                        </li>
                      ))}
                    </ol>
                  )}
                </article>
              ))}
            </div>
          )}

          <p className="visually-hidden" aria-live="polite" aria-atomic="true">{streamAnnouncement}</p>

          {notice && <p className="notice" role="alert">{notice}</p>}
          <form
            className="composer"
            onSubmit={(event) => {
              event.preventDefault();
              void sendMessage();
            }}
          >
            <label className="visually-hidden" htmlFor="message-input">Message Genie</label>
            <textarea
              id="message-input"
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={handleComposerKey}
              placeholder="Tell Genie what you’re looking for…"
              rows={2}
              value={draft}
            />
            <div className="composer-footer">
              <span>Ctrl / ⌘ + Enter to send</span>
              <button className="button button-primary" disabled={busy || !draft.trim()} type="submit">
                {busy ? "Working…" : "Send"}
              </button>
            </div>
          </form>
        </section>

        <aside id="cart-panel" className={`cart-panel ${showMobileCart ? "mobile-visible" : ""}`} aria-labelledby="cart-title">
          <div className="cart-heading">
            <div>
              <p className="eyebrow">Your order</p>
              <h2 id="cart-title">Cart</h2>
            </div>
            <button className="mobile-back text-button" onClick={() => setShowMobileCart(false)} type="button">Back to chat</button>
          </div>
          {cart.restaurant_name && <p className="restaurant-name">{cart.restaurant_name}</p>}
          {cart.items.length === 0 ? (
            <p className="empty-cart">Your cart is empty.</p>
          ) : (
            <ul className="cart-items">
              {cart.items.map((item) => (
                <li className="cart-item" key={item.dish_id}>
                  <div className="cart-item-copy">
                    <span className="cart-item-name">{item.name}</span>
                    <span className="cart-item-price">{formatRupees(item.unit_price)} each</span>
                  </div>
                  <div className="quantity-control" aria-label={`Quantity for ${item.name}`}>
                    <button aria-label={`Remove one ${item.name}`} disabled={cartBusy === item.dish_id} onClick={() => void changeQuantity(item, item.quantity - 1)} type="button">−</button>
                    <span aria-live="polite">{item.quantity}</span>
                    <button aria-label={`Add one ${item.name}`} disabled={cartBusy === item.dish_id} onClick={() => void changeQuantity(item, item.quantity + 1)} type="button">+</button>
                  </div>
                  <span className="line-total">{formatRupees(item.line_total)}</span>
                </li>
              ))}
            </ul>
          )}

          {cart.items.length > 0 && (
            <div className="cart-total-row">
              <span>Total</span>
              <strong>{formatRupees(cart.total)}</strong>
            </div>
          )}

          {cart.items.length > 0 && !pendingPreview && !order && (
            <button
              className="button button-primary review-button"
              disabled={busy}
              onClick={() => void sendMessage("Preview my order")}
              type="button"
            >
              {busy ? "Working…" : "Review order"}
            </button>
          )}

          {pendingPreview && (
            <section className="preview-panel" aria-labelledby="preview-title">
              <p className="eyebrow">Review before placing</p>
              <h3 id="preview-title">Order preview</h3>
              <p className="preview-restaurant">{pendingPreview.restaurant?.name ?? cart.restaurant_name}</p>
              <ul className="preview-items">
                {pendingPreview.items.map((item) => (
                  <li key={item.dish_id}>
                    <span>{item.quantity} × {item.name}</span>
                    <strong>{formatRupees(item.line_total)}</strong>
                  </li>
                ))}
              </ul>
              <div className="preview-total"><span>Total</span><strong>{formatRupees(pendingPreview.total)}</strong></div>
              <p className="preview-eta">Estimated delivery · {pendingPreview.eta_minutes} min</p>
              {pendingPreview.additional_confirmation_required && (
                <p className="high-value-note">This total is above ₹2,000 and needs a second confirmation.</p>
              )}
              <button className="button button-primary confirm-button" disabled={busy} onClick={() => void confirmOrder(requiresSecondConfirmation)} type="button">
                {busy ? "Please wait…" : requiresSecondConfirmation ? "Confirm and place order" : pendingPreview.additional_confirmation_required ? "Confirm this total" : "Confirm and place order"}
              </button>
            </section>
          )}

          {order && orderHistoryExpanded && (
            <section className="order-panel" aria-labelledby="order-title">
              <p className="eyebrow">Order status</p>
              <h3 id="order-title">{order.restaurant_name}</h3>
              <p className="order-status">{order.status.replaceAll("_", " ")}</p>
              <p className="order-eta">Estimated delivery · {order.eta_minutes} min</p>
              <div className="order-actions">
                <button className="button button-secondary" onClick={() => void refreshOrder()} type="button">Refresh status</button>
                {["PLACED", "ACCEPTED"].includes(order.status) && (
                  <button className="text-button cancel-action" disabled={busy} onClick={() => void cancelOrder()} type="button">Cancel order</button>
                )}
              </div>
            </section>
          )}

          <section className="order-history" aria-labelledby="order-history-title">
            <div className="order-history-heading">
              <h3 id="order-history-title">Your orders</h3>
              <button
                className="text-button"
                aria-expanded={orderHistoryExpanded}
                aria-controls="order-history-content"
                onClick={() => setOrderHistoryExpanded((expanded) => !expanded)}
                type="button"
              >
                {orderHistoryExpanded ? "Hide" : "Show"}
              </button>
            </div>
            <div id="order-history-content" hidden={!orderHistoryExpanded}>
              {orderHistory.length === 0 ? (
                <p className="order-history-empty">Orders you place will appear here.</p>
              ) : (
                <ul className="order-history-list">
                  {orderHistory.map((item) => (
                    <li className="order-history-item" key={item.id}>
                      <div className="order-history-copy">
                        <strong>{item.restaurant_name}</strong>
                        <span>{new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" }).format(new Date(item.created_at))}</span>
                        <span>{item.status.replaceAll("_", " ")} · {formatRupees(item.total)}</span>
                      </div>
                      <button className="text-button" disabled={busy} onClick={() => void openOrder(item.id)} type="button">
                        Track
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          <p className="cart-footnote">Prices and restrictions are checked by Twiggy before confirmation.</p>
        </aside>
      </div>
    </main>
  );
}
