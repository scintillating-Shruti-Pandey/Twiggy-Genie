# Genie Frontend Design System

**Status:** Design system for Milestone 8, based on the approved Next.js/TypeScript stack. The frontend scaffold and workspace are implemented. Desktop, tablet, mobile, keyboard, cart, preview, high-value confirmation, placement, cancellation, and contextual MCP tool-error flows received manual review. No Design Slop Cop run is claimed.

## Product direction

Build an ordering workspace around the conversation and the current cart. The conversation is the main work area; the cart stays visible beside it on wide screens and becomes a clearly reachable cart section on small screens. Tool activity appears inline with the message that caused it. Dish, price, ETA, preview, and confirmation information use the same visual language as the cart.

Use a restrained food-commerce palette with warm off-white surfaces, dark green actions, charcoal text, and a muted clay accent for attention states. Do not use generated restaurant imagery, decorative gradients, fake reviews, or marketing statistics. The product name appears as plain text until a real logo is designed.

## Tokens

| Role | Value | Use |
|---|---|---|
| Canvas | `#F6F5F0` | Page background |
| Surface | `#FFFFFF` | Conversation and cart working surfaces |
| Primary ink | `#202923` | Main text and headings |
| Secondary ink | `#5F6B63` | Supporting text and timestamps |
| Primary action | `#245B43` | Main actions and selected navigation |
| Primary action hover | `#194832` | Hover and pressed states |
| Border | `#D9DED8` | Separators, inputs, and restrained panel edges |
| Attention | `#A24731` | Errors and high-value confirmation emphasis |
| Focus | `#155FCC` | Keyboard focus outline |

Use the system sans-serif stack for interface text. Use a restrained serif face only for the product wordmark and major page title if it is available locally; body, prices, controls, and traces remain sans-serif. Do not add a font package or remote font dependency for the first pass.

Spacing uses a 4 px base: 4, 8, 12, 16, 24, 32, and 48 px. Controls use a 6 px radius; larger work surfaces use 10 px. Avoid pill-shaped controls except for a genuinely compact status indicator. Use a 1 px border for panel separation rather than nested shadows.

## Components and interaction

- **Header:** product name, current account, and account actions. Keep navigation to the few destinations that exist.
- **Conversation:** readable message column, multiline composer, and a send button. Stream text as it arrives. Keep focus in the composer after sending unless an error requires attention.
- **Tool activity:** a compact inline sequence with the real tool name and a clear running/completed/error state. Show only redacted public summaries returned by the backend; never construct a trace in the browser.
- **Dish options:** use a short list with dish name, price, spice, and relevant eligibility information. Use restaurant/menu sections only when multiple venues are present.
- **Cart:** item name, quantity controls, line total, and order total. Put edits next to the affected item. Explain a rejected edit in place.
- **Preview:** show restaurant, item quantities, canonical prices, total, ETA, and applicable dietary/allergen details before enabling confirmation. A normal confirmation is one explicit button. An order above INR 2,000 presents the additional second action only after the first backend confirmation succeeds.
- **Order result:** display a placed state only after the backend returns success. Track status using the order response and existing order-status API.
- **Errors:** keep the message close to the action that failed and offer a specific retry or correction when known.

## Layout and accessibility

At wide widths, use a bounded conversation column and a narrower persistent cart column. Keep a shared page header and align both columns to the same content grid. At tablet widths, reduce outer margins and preserve readable line lengths. At mobile widths, use a single column and a persistent cart entry point that announces item count and total without obscuring the composer.

All controls need visible keyboard focus, labels available to assistive technology, and touch targets of at least 44 px. Announce new streamed replies and order state changes without announcing every token. Respect reduced-motion settings; no animation is needed for ordinary tool progress. Ensure text and controls meet WCAG AA contrast, including error and disabled states.

## Browser-to-backend boundary

Keep the browser on one origin and proxy API requests through Next.js route handlers to the FastAPI origin. Forward the session cookie and stream `/api/chat/stream` without buffering. Do not expose the internal MCP token or model endpoint to the browser. The existing backend is the authority for profile restrictions, cart state, order previews, and confirmations.

## Manual review before completion

Review the rendered page at mobile, tablet, and desktop widths; use keyboard-only navigation; inspect streaming, tool errors, empty cart, populated cart, normal preview, and high-value second confirmation. Check alignment, contrast, line length, unnecessary labels, and repeated containers. Record findings and fixes in `TESTING.md`. No Design Slop Cop run is claimed; use the documented manual review unless the tool becomes available and is approved.
