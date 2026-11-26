import type { CSSProperties } from "react";
import styles from "../../styles/components.module.css";

export type GriidSkeletonProps = {
  width?: number | string;
  height?: number | string;
  circle?: boolean;
  className?: string;
  style?: CSSProperties;
};

export function GriidSkeleton({ width = "100%", height = 16, circle = false, className = "", style }: GriidSkeletonProps) {
  return (
    <span
      className={`${styles.skeleton} ${circle ? styles.skeletonCircle : ""} ${className}`.trim()}
      style={{ width, height, ...style }}
      aria-hidden="true"
    />
  );
}
