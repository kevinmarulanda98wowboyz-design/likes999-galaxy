import styles from "./FullBleedBanner.module.css";

export function FullBleedBanner({
  src,
  alt,
  width,
  height,
  bleed = false,
  priority = false,
  className = ""
}: {
  src: string;
  alt: string;
  width: number;
  height: number;
  bleed?: boolean;
  priority?: boolean;
  className?: string;
}) {
  return (
    <div className={`${styles.banner} ${bleed ? styles.bleed : ""} ${className}`.trim()}>
      <img
        src={src}
        alt={alt}
        width={width}
        height={height}
        loading={priority ? "eager" : "lazy"}
        fetchPriority={priority ? "high" : "auto"}
        decoding="async"
      />
    </div>
  );
}
