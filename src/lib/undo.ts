"use client";
/* تراجع داخل الشاشة قبل الحفظ: Ctrl+Z يرجّع آخر تعديل، وCtrl+Y أو Ctrl+Shift+Z يرجّعه تاني.
   بيشتغل والكيبورد عربي — بنقرا e.code (KeyZ/KeyY) مش e.key.
   بعد الحفظ مفيش تراجع: التصحيح بيمشي على المستند نفسه (تعديل/إلغاء). */
import { useCallback, useEffect, useRef, useState } from "react";

export function useUndoState<T>(initial: T, limit = 60) {
  const [value, setValue] = useState<T>(initial);
  const past = useRef<T[]>([]);
  const future = useRef<T[]>([]);

  const set = useCallback((next: T | ((prev: T) => T)) => {
    setValue((prev) => {
      const resolved = typeof next === "function" ? (next as (p: T) => T)(prev) : next;
      past.current.push(prev);
      if (past.current.length > limit) past.current.shift();
      future.current = [];
      return resolved;
    });
  }, [limit]);

  const undo = useCallback(() => {
    setValue((cur) => {
      if (!past.current.length) return cur;
      const prev = past.current.pop() as T;
      future.current.push(cur);
      return prev;
    });
  }, []);

  const redo = useCallback(() => {
    setValue((cur) => {
      if (!future.current.length) return cur;
      const nxt = future.current.pop() as T;
      past.current.push(cur);
      return nxt;
    });
  }, []);

  /** بعد الحفظ: التاريخ بيتفضّى — مفيش تراجع على حاجة اتحفظت. */
  const reset = useCallback((v: T) => { past.current = []; future.current = []; setValue(v); }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      if (e.code === "KeyZ" && !e.shiftKey) { e.preventDefault(); undo(); }
      else if (e.code === "KeyY" || (e.code === "KeyZ" && e.shiftKey)) { e.preventDefault(); redo(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [undo, redo]);

  return { value, set, undo, redo, reset, canUndo: past.current.length > 0, canRedo: future.current.length > 0 };
}
