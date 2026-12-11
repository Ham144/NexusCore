import { http } from "./http";

export const authApi = {
  loginLdap: (body) => http("/api/auth/login/ldap", { method: "POST", body }),
  me: () => http("/api/auth/getUserInfo"),
};
