export type Role = "owner" | "admin" | "agent";

export type Permission =
  | "tenant:read"
  | "tenant:manage"
  | "users:read"
  | "users:manage"
  | "departments:read"
  | "departments:manage"
  | "audit:read"
  | "channels:manage"
  | "messages:read"
  | "messages:send";

export type Tenant = { id: string; name: string; slug: string; is_active: boolean; created_at: string };

export type Me = {
  user: { id: string; email: string; full_name: string };
  tenant: Tenant;
  role: Role;
  permissions: Permission[];
};

export type Department = {
  id: string;
  name: string;
  description: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
};

export type Member = {
  membership_id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
};

export const ROLE_LABELS: Record<Role, string> = {
  owner: "Proprietário",
  admin: "Administrador",
  agent: "Atendente",
};

export function can(me: Pick<Me, "permissions"> | null | undefined, permission: Permission) {
  return !!me && me.permissions.includes(permission);
}

export type Provider = "meta" | "datafy";

export const PROVIDER_LABELS: Record<Provider, string> = {
  meta: "Meta (API oficial direta)",
  datafy: "Datafy (parceira da Meta)",
};

export type WhatsAppIntegration = {
  id: string;
  provider: Provider;
  phone_number_id: string;
  display_phone_number: string | null;
  access_token_hint: string;
  is_active: boolean;
  webhook_path: string;
  verify_token: string | null;
  updated_at: string;
};

export type MessageStatus = "received" | "accepted" | "sent" | "delivered" | "read" | "failed";

export type Channel = "whatsapp" | "webchat";

export const CHANNEL_LABELS: Record<Channel, string> = { whatsapp: "WhatsApp", webchat: "Site" };

export type Conversation = {
  id: string;
  channel: Channel;
  status: "open" | "closed";
  mode: "bot" | "human";
  assigned_membership_id: string | null;
  customer: { id: string; name: string | null; phone: string | null };
  contact: string;
  last_message_at: string;
  last_message_preview: string | null;
  created_at: string;
  closed_at: string | null;
};

export type ChatMessage = {
  id: string;
  conversation_id: string;
  direction: "inbound" | "outbound";
  sender_type: "customer" | "agent" | "bot";
  sent_by_user_id: string | null;
  message_type: string;
  body: string | null;
  status: MessageStatus;
  error: string | null;
  occurred_at: string;
};

export type Widget = {
  id: string;
  name: string;
  public_key: string;
  allowed_origins: string[];
  greeting: string | null;
  accent_color: string;
  is_active: boolean;
  created_at: string;
};
