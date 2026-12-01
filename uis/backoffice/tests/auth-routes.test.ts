import assert from "node:assert/strict";
import test from "node:test";
import { isPublicBackofficePath } from "../lib/auth-routes";

const inventoryRoutes = [
  "/inventory/products",
  "/inventory/orders",
  "/inventory/orders/inbound",
  "/inventory/orders/outbound",
] as const;

test("all inventory pages require authentication", () => {
  for (const route of inventoryRoutes) {
    assert.equal(
      isPublicBackofficePath(route),
      false,
      `${route} must be protected`,
    );
  }
});

test("only authentication and password recovery entry routes are public", () => {
  const publicRoutes = [
    "/login",
    "/register",
    "/forgot-password",
    "/reset-password",
  ];

  for (const route of publicRoutes) {
    assert.equal(isPublicBackofficePath(route), true);
  }
  assert.equal(isPublicBackofficePath("/"), false);
  assert.equal(isPublicBackofficePath("/login/other"), false);
});
