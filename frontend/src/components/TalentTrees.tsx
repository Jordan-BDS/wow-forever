import clsx from "clsx";
import { useState } from "react";
import { POINTS_PER_TIER, sortedTalents } from "@/lib/talents";
import { Card, Button, Pill } from "@/components/ui";
import { WowheadLink } from "@/components/wowhead";
import {
  COLUMNS,
  type Build,
  type TalentData,
  type TalentTreeData,
  canAdd,
  canRemove,
  pointsInTree,
  tierUnlocked,
} from "@/lib/talents";

interface Props {
  trees: TalentTreeData[];
  build: Build;
  /** Points acquis par talent (sous-ensemble de `build`) ; absent = tout est acquis. */
  acquired?: Build;
  readOnly?: boolean;
  onAdd: (talent: TalentData) => void;
  onRemove: (talent: TalentData) => void;
}

/** Les trois arbres d'une classe, cliquables. */
export function TalentTrees({ trees, build, acquired, readOnly, onAdd, onRemove }: Props) {
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      {trees.map((tree) => (
        <TreeCard
          key={tree.id}
          tree={tree}
          trees={trees}
          build={build}
          acquired={acquired}
          readOnly={readOnly}
          onAdd={onAdd}
          onRemove={onRemove}
        />
      ))}
    </div>
  );
}

export function TalentCalculator(props: Props) {
  const { trees, build, onAdd, onRemove } = props;
  const [branch, setBranch] = useState<number>();
  const [id, setId] = useState<number>();
  const tree = trees.find((t) => t.id === branch) ?? trees[0];
  if (!tree) return null;
  const talent = tree.talents.find((t) => t.id === id) ?? sortedTalents(tree)[0];
  const points = talent ? (build[talent.id] ?? 0) : 0;
  const prereq = tree.talents.find((t) => t.id === talent?.prerequisite);
  return (
    <>
      <div className="choices mb-4">
        {trees.map((t) => (
          <Pill
            key={t.id}
            active={tree.id === t.id}
            onClick={() => {
              setBranch(t.id);
              setId(undefined);
            }}
          >
            {t.name} · {pointsInTree(t, build)}
          </Pill>
        ))}
      </div>
      {talent ? (
        <div className="review-split">
          <TreeCard {...props} tree={tree} selected={talent.id} onSelect={setId} />
          <Card className="review-detail space-y-3" aria-live="polite">
            <div className="eyebrow">
              Rang {points} / {talent.max_rank}
            </div>
            <h2>{talent.name}</h2>
            <div className="choices">
              <Button
                variant="ghost"
                disabled={!canRemove(tree, talent, build)}
                onClick={() => onRemove(talent)}
              >
                − Retirer un point
              </Button>
              <Button disabled={!canAdd(trees, tree, talent, build)} onClick={() => onAdd(talent)}>
                + Ajouter un point
              </Button>
            </div>
            {!tierUnlocked(tree, build, talent.row) && (
              <p>{talent.row * POINTS_PER_TIER} points requis dans les rangées précédentes.</p>
            )}
            {prereq && (
              <p>
                Prérequis · {prereq.name} au rang {talent.prerequisite_rank || prereq.max_rank}
              </p>
            )}
            {talent.rank_spells.length > 0 && (
              <WowheadLink kind="spell" id={talent.rank_spells[Math.max(0, points - 1)]}>
                Description sur Wowhead ↗
              </WowheadLink>
            )}
          </Card>
        </div>
      ) : (
        <Card>Aucun talent dans cette branche.</Card>
      )}
    </>
  );
}

function TreeCard({
  tree,
  selected,
  onSelect,
  trees,
  build,
  acquired,
  readOnly,
  onAdd,
  onRemove,
}: Props & { tree: TalentTreeData; selected?: number; onSelect?: (id: number) => void }) {
  const rows = Math.max(...tree.talents.map((t) => t.row)) + 1;
  const grid: (TalentData | undefined)[][] = Array.from({ length: rows }, () =>
    Array(COLUMNS).fill(undefined),
  );
  for (const talent of tree.talents) grid[talent.row][talent.column] = talent;

  return (
    <Card className="p-3">
      <div className="mb-2 flex items-baseline justify-between">
        <h2 className="font-display text-lg">{tree.name}</h2>
        <span className="font-mono text-sm text-muted">{pointsInTree(tree, build)}</span>
      </div>
      <div className="space-y-1.5">
        {grid.map((cells, row) => {
          const unlocked = tierUnlocked(tree, build, row);
          return (
            <div key={row} className={clsx("grid grid-cols-4 gap-1.5", !unlocked && "opacity-50")}>
              {cells.map((talent, column) =>
                talent ? (
                  <TalentCell
                    key={talent.id}
                    talent={talent}
                    selected={selected === talent.id}
                    onSelect={onSelect}
                    points={build[talent.id] ?? 0}
                    acquiredPoints={acquired ? (acquired[talent.id] ?? 0) : (build[talent.id] ?? 0)}
                    addable={!readOnly && canAdd(trees, tree, talent, build)}
                    removable={!readOnly && canRemove(tree, talent, build)}
                    onAdd={() => onAdd(talent)}
                    onRemove={() => onRemove(talent)}
                  />
                ) : (
                  <div key={column} />
                ),
              )}
            </div>
          );
        })}
      </div>
    </Card>
  );
}

function TalentCell({
  talent,
  selected,
  onSelect,
  points,
  acquiredPoints,
  addable,
  removable,
  onAdd,
  onRemove,
}: {
  talent: TalentData;
  selected: boolean;
  onSelect?: (id: number) => void;
  points: number;
  acquiredPoints: number;
  addable: boolean;
  removable: boolean;
  onAdd: () => void;
  onRemove: () => void;
}) {
  const spellId =
    talent.rank_spells[Math.max(0, Math.min(points, talent.max_rank) - 1)] ?? talent.rank_spells[0];
  const full = points === talent.max_rank;
  const projected = points > acquiredPoints;
  return (
    <div className="relative flex flex-col items-center gap-0.5">
      {!onSelect && removable && (
        <button
          type="button"
          aria-label={`Retirer un point de ${talent.name}`}
          onClick={onRemove}
          className="absolute -top-1 -left-0.5 z-10 hidden size-5 items-center justify-center rounded-full border border-border bg-bg font-mono text-xs leading-none text-muted pointer-coarse:flex"
        >
          −
        </button>
      )}
      <button
        type="button"
        aria-label={`${talent.name} ${points}/${talent.max_rank}`}
        aria-pressed={onSelect ? selected : undefined}
        disabled={!onSelect && !addable && !removable}
        onClick={() => (onSelect ? onSelect(talent.id) : addable && onAdd())}
        onContextMenu={(e) => {
          if (onSelect) return;
          e.preventDefault();
          if (removable) onRemove();
        }}
        className={clsx(
          "relative size-11 rounded border-2 bg-bg transition",
          projected
            ? "border-dashed border-muted"
            : full
              ? "border-gold"
              : points > 0
                ? "border-success"
                : addable
                  ? "border-border hover:border-text"
                  : "border-border/50",
          selected && "ring-2 ring-gold ring-offset-2 ring-offset-bg",
          !onSelect && !addable && !removable && "cursor-default",
        )}
      >
        <img
          src={talent.icon_url}
          alt=""
          className={clsx("size-full rounded-sm", points === 0 && !addable && "grayscale")}
        />
        <span
          className={clsx(
            "absolute -right-1 -bottom-1 rounded border bg-bg px-1 font-mono text-[10px] leading-4",
            projected
              ? "border-muted text-muted"
              : full
                ? "border-gold text-gold"
                : points > 0
                  ? "border-success text-success"
                  : "border-border text-muted",
          )}
          title={projected ? `${acquiredPoints} acquis, ${points - acquiredPoints} projeté(s)` : undefined}
        >
          {projected ? `${acquiredPoints}+${points - acquiredPoints}` : points}/{talent.max_rank}
        </span>
      </button>
      <WowheadLink
        kind="spell"
        id={spellId}
        className="max-w-full truncate text-[10px] text-muted hover:text-text"
      >
        {talent.name}
      </WowheadLink>
    </div>
  );
}
