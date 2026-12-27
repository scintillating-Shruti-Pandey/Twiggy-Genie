export type User = {
  id: string;
  email: string | null;
  profile: {
    diet: "veg" | "jain" | "eggetarian" | "nonveg";
    allergens: string[];
    city: string;
    budget: string | number;
  };
  addresses: Address[];
};

export type Address = {
  id: string;
  label: string | null;
  address_text: string;
  city: string;
  is_default: boolean;
};

export type CartItem = {
  dish_id: string;
  name: string;
  quantity: number;
  unit_price: string | number;
  line_total: string | number;
  diet_class: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  allergens: string[];
  spice_level: number;
  prep_minutes: number;
};

export type Cart = {
  id: string | null;
  version: number;
  restaurant_id: string | null;
  restaurant_name: string | null;
  is_open: boolean | null;
  items: CartItem[];
  subtotal: string | number;
  total: string | number;
};

export type Preview = {
  restaurant: { id?: string; name?: string } | null;
  items: CartItem[];
  subtotal: string | number;
  total: string | number;
  eta_minutes: number;
  additional_confirmation_required: boolean;
};

export type Order = {
  id: string;
  status: "PLACED" | "ACCEPTED" | "PREPARING" | "OUT_FOR_DELIVERY" | "DELIVERED" | "CANCELLED";
  restaurant_name: string;
  address_snapshot: string;
  total: string | number;
  eta_minutes: number;
};

export type OrderHistoryItem = {
  id: string;
  status: Order["status"];
  restaurant_name: string;
  total: string | number;
  eta_minutes: number;
  created_at: string;
};

export type ToolActivity = {
  name: string;
  status: "running" | "complete" | "error";
  summary?: Record<string, unknown>;
  error?: string;
};

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  text: string;
  tools: ToolActivity[];
};

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    ...init,
    credentials: "same-origin",
    cache: "no-store",
    headers: {
      ...(init.body ? { "content-type": "application/json" } : {}),
      ...init.headers,
    },
  });

  if (response.status === 204) return undefined as T;

  const contentType = response.headers.get("content-type") ?? "";
  const payload = contentType.includes("application/json") ? await response.json() : null;
  if (!response.ok) {
    const message = payload?.error?.message ?? payload?.detail?.message ?? payload?.detail ?? "Twiggy could not complete that request.";
    throw new ApiError(typeof message === "string" ? message : "Twiggy could not complete that request.", response.status);
  }
  return payload as T;
}

export function formatRupees(value: string | number): string {
  const amount = typeof value === "number" ? value : Number(value);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number.isFinite(amount) ? amount : 0);
}

export function displayError(error: unknown): string {
  return error instanceof Error ? error.message : "Twiggy could not complete that request.";
}
