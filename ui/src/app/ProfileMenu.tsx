import { useQuery } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState } from "react";
import { Button, Caption, Field, Select } from "@/components";
import { useAuth } from "@/auth/AuthContext";
import { queries } from "@/data/queries";
import styles from "./ProfileMenu.module.css";
import { useAppearance } from "./theme";

/** The avatar button: who is signed in, theme and brand colour. */
export function ProfileMenu() {
  const user = useQuery(queries.currentUser());
  const { username, roles, signOut } = useAuth();
  const { theme, brand, toggleTheme, setBrand } = useAppearance();
  const [open, setOpen] = useState(false);
  const menuId = useId();
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onPointer = (e: MouseEvent) => {
      if (e.target instanceof Node && !root.current?.contains(e.target)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div className={styles.root} ref={root}>
      <button
        type="button"
        className={styles.avatar}
        aria-label="Profile menu: users, approvals, theme"
        aria-expanded={open}
        aria-controls={menuId}
        onClick={() => {
          setOpen((o) => !o);
        }}
      >
        {username ? username.slice(0, 2).toUpperCase() : (user.data?.initials ?? "··")}
      </button>
      {open && (
        <div id={menuId} className={styles.menu}>
          <div>
            <div className={styles.name}>{username ?? user.data?.name}</div>
            <Caption>{roles.join(", ") || "No role"}</Caption>
          </div>
          <Button onClick={toggleTheme}>{theme === "dark" ? "Light theme" : "Dark theme"}</Button>
          <Field label="Brand colour">
            <Select
              value={brand}
              onChange={(e) => {
                setBrand(e.target.value === "blue" ? "blue" : "teal");
              }}
            >
              <option value="teal">Teal</option>
              <option value="blue">Blue</option>
            </Select>
          </Field>
          <Button onClick={signOut}>Sign out</Button>
        </div>
      )}
    </div>
  );
}
