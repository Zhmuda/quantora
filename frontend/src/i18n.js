import React from "react";
import english from "./en.json";

const en = localStorage.getItem("quantora.lang") === "en";
document.documentElement.lang = en ? "en" : "ru";
if (en) document.title = "Quantora · Asset analysis";

export function translate(value) {
  if (!en || typeof value !== "string") return value;
  const key = value.trim().replace(/\s+/g, " ");
  if (!Object.hasOwn(english, key)) return value;
  return value.replace(value.trim(), () => english[key]);
}

// Translate only presentation strings, preserving form values and API identifiers.
export function ui(type, props, ...children) {
  if (en && (typeof type === "string" || type === React.Fragment)) {
    if (type === "option" && props?.value == null && typeof children[0] === "string") {
      props = { ...props, value: children[0] };
    }
    for (const attr of ["title", "aria-label", "placeholder", "alt"]) {
      if (typeof props?.[attr] === "string") props = { ...props, [attr]: translate(props[attr]) };
    }
    children = children.map(translate);
  }
  return React.createElement(type, props, ...children);
}
