export type Role = "owner" | "admin" | "agent";

export type Permission =
  | "tenant:read"
  | "tenant:manage"
  | "users:read"
  | "users:manage"
  | "departments:read"
  | "departments:manage"
  | "audit:read";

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
