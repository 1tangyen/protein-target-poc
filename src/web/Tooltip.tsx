import React, { useState, useCallback, useRef } from "react";
import ReactDOM from "react-dom";

interface TooltipProps {
  content: string;
  children: React.ReactElement;
}

const TOOLTIP_WIDTH = 240;
const TOOLTIP_OFFSET = 10; // gap between element top and tooltip bottom
const VIEWPORT_PAD = 8;

const Tooltip: React.FC<TooltipProps> = ({ content, children }) => {
  const [visible, setVisible] = useState(false);
  const [pos, setPos] = useState({ x: 0, y: 0 });
  const hideTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const show = useCallback((e: React.MouseEvent<HTMLElement>) => {
    if (hideTimer.current) clearTimeout(hideTimer.current);
    const rect = e.currentTarget.getBoundingClientRect();
    // Center horizontally on the trigger, then clamp to viewport
    let x = rect.left + rect.width / 2 - TOOLTIP_WIDTH / 2;
    x = Math.max(VIEWPORT_PAD, Math.min(x, window.innerWidth - TOOLTIP_WIDTH - VIEWPORT_PAD));
    // Position above the trigger
    const y = rect.top - TOOLTIP_OFFSET;
    setPos({ x, y });
    setVisible(true);
  }, []);

  const hide = useCallback(() => {
    hideTimer.current = setTimeout(() => setVisible(false), 80);
  }, []);

  const child = React.cloneElement(children, {
    onMouseEnter: show,
    onMouseLeave: hide,
  });

  return (
    <>
      {child}
      {visible && ReactDOM.createPortal(
        <div className="tl-tooltip" style={{ left: pos.x, top: pos.y }}>
          {content}
          <div className="tl-tooltip-arrow" />
        </div>,
        document.body
      )}
    </>
  );
};

export default Tooltip;
