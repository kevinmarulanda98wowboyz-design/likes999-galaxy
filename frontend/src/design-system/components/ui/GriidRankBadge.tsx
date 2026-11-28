import { Icon } from "../../../components/foundation/Icon";
import styles from "../../styles/components.module.css";

export type GriidRank = "bronce" | "plata" | "oro" | "platino" | "diamante" | "heroico" | "gran-maestro";

const RANK_LABEL: Record<GriidRank, string> = {
  bronce: "Bronce",
  plata: "Plata",
  oro: "Oro",
  platino: "Platino",
  diamante: "Diamante",
  heroico: "Heroico",
  "gran-maestro": "Gran Maestro"
};

const RANK_CLASS: Record<GriidRank, string> = {
  bronce: styles.rankBronze,
  plata: styles.rankSilver,
  oro: styles.rankGold,
  platino: styles.rankPlatinum,
  diamante: styles.rankDiamond,
  heroico: styles.rankHeroic,
  "gran-maestro": styles.rankGrandmaster
};

export function GriidRankBadge({ rank, label, className = "" }: { rank: GriidRank; label?: string; className?: string }) {
  return (
    <span className={`${styles.rankBadge} ${RANK_CLASS[rank]} ${className}`.trim()}>
      <Icon name="military_tech" size={14} />
      {label ?? RANK_LABEL[rank]}
    </span>
  );
}
