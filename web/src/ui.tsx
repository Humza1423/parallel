import {
  useEffect,
  useRef,
  type ReactNode,
  type ButtonHTMLAttributes,
} from "react";
import { X, LoaderCircle, AlertCircle } from "lucide-react";

export function Brand() {
  return (
    <div className="brand">
      <img alt="" width={29} height={29} src="/mark.svg" />
      Parallel
    </div>
  );
}

export function Credits() {
  return (
    <span className="credits">
      <a href="https://github.com/rayanali2" target="_blank" rel="noreferrer">
        Rayan Ali
      </a>{" "}
      <span>·</span>{" "}
      <a href="https://github.com/Humza1423" target="_blank" rel="noreferrer">
        Hamzah Ali
      </a>
    </span>
  );
}

export function IconButton({
  label,
  children,
  className = "",
  ...attributes
}: ButtonHTMLAttributes<HTMLButtonElement> & { label: string }) {
  return (
    <button
      type="button"
      className={"icon " + className}
      aria-label={label}
      title={label}
      {...attributes}
    >
      {children}
    </button>
  );
}

export function Modal({
  title,
  children,
  onClose,
  extra = "",
  lock = false,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
  extra?: string;
  lock?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      aria-label={title}
      ref={ref}
      className={extra}
      onCancel={(e) => {
        e.preventDefault();
        if (!lock) onClose();
      }}
      onClick={(e) => {
        if (!lock && e.currentTarget === e.target) {
          const r = e.currentTarget.getBoundingClientRect();
          if (
            e.clientX < r.left ||
            e.clientX > r.right ||
            e.clientY < r.top ||
            e.clientY > r.bottom
          )
            onClose();
        }
      }}
    >
      <div className="sheet-title">
        <h2>{title}</h2>
        <IconButton label="Close" onClick={onClose} disabled={lock}>
          <X />
        </IconButton>
      </div>
      {children}
    </dialog>
  );
}

export function ErrorLine({
  error,
  onClear,
}: {
  error: string;
  onClear?: () => void;
}) {
  return error ? (
    <div role="alert" className="error">
      <AlertCircle size={18} />
      <span>{error}</span>
      {onClear && (
        <IconButton label="Dismiss error" onClick={onClear}>
          <X size={15} />
        </IconButton>
      )}
    </div>
  ) : null;
}
export function Busy() {
  return <LoaderCircle size={16} className="spin" aria-label="Working" />;
}
export function Loading() {
  return (
    <div className="loading">
      <Brand />
      <Busy />
    </div>
  );
}

import type { Contact } from "./model";
export function Portrait({
  contact,
  size = 38,
}: {
  contact: Pick<Contact, "name" | "portrait">;
  size?: number;
}) {
  const filename = contact.portrait?.split("/").at(-1);
  if (filename && /^(tess|nina|maya)\.jpg$/.test(filename))
    return (
      <img
        className="portrait"
        alt=""
        src={"/assets/portraits/" + filename}
        width={size}
        height={size}
      />
    );
  return (
    <span aria-hidden className={"portrait initial s" + size}>
      {contact.name.trim().slice(0, 1).toUpperCase()}
    </span>
  );
}
