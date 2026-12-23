import { createLink } from "@tanstack/react-router";
import { clsx } from "clsx";
import { forwardRef, type AnchorHTMLAttributes, type ButtonHTMLAttributes } from "react";
import styles from "./Button.module.css";

export type ButtonVariant = "primary" | "secondary" | "danger";
export type ButtonSize = "normal" | "small";

interface StyleProps {
  variant?: ButtonVariant;
  size?: ButtonSize;
}

function buttonClass({ variant = "secondary", size = "normal" }: StyleProps, extra?: string) {
  return clsx(styles.button, styles[variant], size === "small" && styles.small, extra);
}

export type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & StyleProps;

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant, size, className, type = "button", ...rest },
  ref,
) {
  return <button ref={ref} type={type} className={buttonClass({ variant, size }, className)} {...rest} />;
});

type AnchorProps = AnchorHTMLAttributes<HTMLAnchorElement> & StyleProps;

const ButtonAnchor = forwardRef<HTMLAnchorElement, AnchorProps>(function ButtonAnchor(
  { variant, size, className, children, ...rest },
  ref,
) {
  return (
    <a ref={ref} className={buttonClass({ variant, size }, className)} {...rest}>
      {children}
    </a>
  );
});

/** A router link that looks like a button. */
export const ButtonLink = createLink(ButtonAnchor);
