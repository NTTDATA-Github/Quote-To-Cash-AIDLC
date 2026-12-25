import { useQuery } from "@tanstack/react-query";
import { clsx } from "clsx";
import { useEffect, useId, useRef, useState } from "react";
import { Button, Caption, Field, Select } from "@/components";
import { useAuth } from "@/auth/AuthContext";
import { queries } from "@/data/queries";
import styles from "./ProfileMenu.module.css";
import { useAppearance } from "./theme";

// Matches ProfileMenu.module.css's menu-out duration (--duration-fast) — the menu stays
// mounted this long after a close so the exit animation can play instead of a hard cut.
const CLOSE_MS = 120;

/** The avatar button: who is signed in, theme and brand colour. */
export function ProfileMenu() {
  const user = useQuery(queries.currentUser());
  const { username, roles, signOut } = useAuth();
  const { theme, brand, toggleTheme, setBrand } = useAppearance();
  const [open, setOpen] = useState(false);
  const [closing, setClosing] = useState(false);
  const menuId = useId();
  const root = useRef<HTMLDivElement>(null);

  const close = () => {
    setOpen(false);
    setClosing(true);
  };

  useEffect(() => {
    if (!closing) return;
    const timer = setTimeout(() => {
      setClosing(false);
    }, CLOSE_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [closing]);

  useEffect(() => {
    if (!open) return;
    const onPointer = (e: MouseEvent) => {
      if (e.target instanceof Node && !root.current?.contains(e.target)) close();
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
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
          if (open) close();
          else {
            setClosing(false);
            setOpen(true);
          }
        }}
      >
        {username ? username.slice(0, 2).toUpperCase() : (user.data?.initials ?? "··")}
      </button>
      {(open || closing) && (
        <div id={menuId} className={clsx(styles.menu, closing && styles.closing)}>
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
