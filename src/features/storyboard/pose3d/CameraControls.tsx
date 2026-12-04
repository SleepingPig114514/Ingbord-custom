import { useEffect, useRef, useState } from 'react';
import type { ChangeEvent } from 'react';
import { useProjectStore } from '../../../store/projectStore';
import { Framing, CameraAngle } from '../../../types';
import { useTranslation } from '../../../i18n/useTranslation';
import { getAssetPath } from '../../../utils/pathUtils';

interface CameraControlsProps {
  shotId: string;
}

/** 视角（fov）滑块配置：与 three PerspectiveCamera 的有效范围一致 */
const FOV_MIN = 5;
const FOV_MAX = 170;
const FOV_STEP = 1;
const FOV_DEFAULT = 50;

/** 倾斜（roll）滑块配置：与 PoseEditorCanvas 的 resolveRoll 一致，单位度 */
const ROLL_MIN = -180;
const ROLL_MAX = 180;
const ROLL_STEP = 1;
const ROLL_DEFAULT = 0;

function clampFov(value: number): number {
  if (!Number.isFinite(value)) return FOV_DEFAULT;
  return Math.min(FOV_MAX, Math.max(FOV_MIN, Math.round(value)));
}

function clampRoll(value: number): number {
  if (!Number.isFinite(value)) return ROLL_DEFAULT;
  return Math.min(ROLL_MAX, Math.max(ROLL_MIN, Math.round(value)));
}

/** 读镜头里存的 fov：优先 scene.camera.fov，其次 camera.fov，都没有用 50，并夹到 5-170 */
function readShotFov(shot: any): number {
  const pose3d = shot?.sourceParams?.pose3d;
  const raw = pose3d?.scene?.camera?.fov ?? pose3d?.camera?.fov;
  return raw === undefined || raw === null ? FOV_DEFAULT : clampFov(Number(raw));
}

/** 读镜头里存的 roll：优先 scene.camera.roll（撤销写的是它），其次 camera.roll，都没有用 0，并夹到 ±180 */
function readShotRoll(shot: any): number {
  const pose3d = shot?.sourceParams?.pose3d;
  const raw = pose3d?.scene?.camera?.roll ?? pose3d?.camera?.roll;
  return raw === undefined || raw === null ? ROLL_DEFAULT : clampRoll(Number(raw));
}

const defaultFraming: Framing[] = ['CU', 'MS', 'WS', 'ECU', 'ELS'];

const defaultAngles = [
  { angle: 'eye' as CameraAngle, height: 1.6, label: 'Eye (1.6m)' },
  { angle: 'low' as CameraAngle, height: 1.2, label: 'Low (1.2m)' },
  { angle: 'high' as CameraAngle, height: 2.0, label: 'High (2.0m)' },
  { angle: 'low' as CameraAngle, height: 0.8, label: 'Low (0.8m)' },
  { angle: 'high' as CameraAngle, height: 2.5, label: 'High (2.5m)' },
  { angle: 'eye' as CameraAngle, height: 1.4, label: 'Eye (1.4m)' },
  { angle: 'eye' as CameraAngle, height: 1.8, label: 'Eye (1.8m)' },
];

function formatAngleLabel(
  language: string,
  angle: CameraAngle,
  height: number,
  t: (key: any) => string
): string {
  const angleLabel = t(`cameraAngle.${angle}` as any);
  if (language === 'zh') {
    return `${angleLabel}（${height}米）`;
  }
  return `${angleLabel} (${height}m)`;
}

export function CameraControls({ shotId }: CameraControlsProps) {
  const { t, language } = useTranslation();
  const getShot = useProjectStore((state) => state.getShot);
  const updateShot = useProjectStore((state) => state.updateShot);
  const [framingOptions, setFramingOptions] = useState<Framing[]>(defaultFraming);
  const [anglePresets, setAnglePresets] = useState(defaultAngles);
  const [expanded, setExpanded] = useState(true);

  // 订阅本镜头：外部（撤销 / 换镜头）改了 fov 时，滑块跟着同步（getShot 是稳定引用，不会触发重渲染）
  const storedFov = useProjectStore((state) => {
    const s: any = state.project?.shots?.find((x) => x.id === shotId);
    return readShotFov(s);
  });
  const [fovDraft, setFovDraft] = useState<number>(storedFov);
  const fovDraftRef = useRef<number>(storedFov);
  /** 拖动/按键调整中：期间不回写外部值，松开才写盘 */
  const fovDraggingRef = useRef(false);

  // 倾斜（roll）：同样的口令 —— 拖动只派事件，松手才写盘
  const storedRoll = useProjectStore((state) => {
    const s: any = state.project?.shots?.find((x) => x.id === shotId);
    return readShotRoll(s);
  });
  const [rollDraft, setRollDraft] = useState<number>(storedRoll);
  const rollDraftRef = useRef<number>(storedRoll);
  const rollDraggingRef = useRef(false);

  useEffect(() => {
    if (fovDraggingRef.current) return;
    fovDraftRef.current = storedFov;
    setFovDraft(storedFov);
  }, [storedFov, shotId]);

  useEffect(() => {
    if (rollDraggingRef.current) return;
    rollDraftRef.current = storedRoll;
    setRollDraft(storedRoll);
  }, [storedRoll, shotId]);

  useEffect(() => {
    const load = async () => {
      try {
        const res = await fetch(getAssetPath('/models/cameras/camera-presets.json'));
        if (!res.ok) return;
        const data = await res.json();
        if (Array.isArray(data.framing) && data.framing.length > 0) {
          setFramingOptions(data.framing as Framing[]);
        }
        if (Array.isArray(data.angles) && data.angles.length > 0) {
          setAnglePresets(data.angles.map((a: any) => ({
            angle: (a.angle || 'eye') as CameraAngle,
            height: Number(a.height) ?? 1.6,
            label: a.label || `${a.angle} (${a.height}m)`,
          })));
        }
      } catch {
        // 使用默认预设
      }
    };
    load();
  }, []);

  const shot = getShot(shotId);
  if (!shot) return null;

  const handleFramingChange = (framing: Framing) => {
    updateShot(shotId, { framing });
  };

  const handlePresetSelect = (preset: { angle: CameraAngle }) => {
    updateShot(shotId, { cameraAngle: preset.angle });
  };

  const setFovLocal = (value: number) => {
    fovDraftRef.current = value;
    setFovDraft(value);
  };

  /** 只让 3D 视图即时改相机，不写盘 */
  const dispatchFov = (fov: number, commit: boolean) => {
    window.dispatchEvent(
      new CustomEvent('pose3d:fov', { detail: { shotId, fov, commit } })
    );
  };

  /** 松手写盘：同时写 pose3d.camera.fov 与 pose3d.scene.camera.fov（scene 不存在就不造） */
  const persistFov = (fov: number) => {
    const store = useProjectStore.getState();
    const current: any = store.getShot(shotId);
    if (!current) return;
    const prevSource = current.sourceParams || {};
    const prevPose = prevSource.pose3d || {};
    const nextPose: any = {...prevPose, camera: {...(prevPose.camera || {}), fov}};
    const prevScene = prevPose.scene;
    if (prevScene && prevScene.camera) {
      nextPose.scene = {...prevScene, camera: {...prevScene.camera, fov}};
    }
    store.updateShot(
      shotId,
      { sourceParams: {...prevSource, pose3d: nextPose} } as any,
      // 视角归 3D 姿态栈（PoseEditorCanvas 的 undoStackRef），不进分镜板撤销栈
      { history: 'skip' }
    );
  };

  const handleFovInput = (event: ChangeEvent<HTMLInputElement>) => {
    const fov = clampFov(Number(event.target.value));
    fovDraggingRef.current = true;
    setFovLocal(fov);
    dispatchFov(fov, false);
  };

  const handleFovCommit = () => {
    if (!fovDraggingRef.current) return;
    fovDraggingRef.current = false;
    const fov = clampFov(fovDraftRef.current);
    setFovLocal(fov);
    dispatchFov(fov, true);
    persistFov(fov);
  };

  const handleFovReset = () => {
    fovDraggingRef.current = false;
    setFovLocal(FOV_DEFAULT);
    dispatchFov(FOV_DEFAULT, true);
    persistFov(FOV_DEFAULT);
  };

  const setRollLocal = (value: number) => {
    rollDraftRef.current = value;
    setRollDraft(value);
  };

  /** 只让 3D 视图即时改倾斜，不写盘 */
  const dispatchRoll = (roll: number, commit: boolean) => {
    window.dispatchEvent(
      new CustomEvent('pose3d:roll', { detail: { shotId, roll, commit } })
    );
  };

  /** 松手写盘：同时写 pose3d.camera.roll 与 pose3d.scene.camera.roll（scene 不存在就不造） */
  const persistRoll = (roll: number) => {
    const store = useProjectStore.getState();
    const current: any = store.getShot(shotId);
    if (!current) return;
    const prevSource = current.sourceParams || {};
    const prevPose = prevSource.pose3d || {};
    const nextPose: any = { ...prevPose, camera: { ...(prevPose.camera || {}), roll } };
    const prevScene = prevPose.scene;
    if (prevScene && prevScene.camera) {
      nextPose.scene = { ...prevScene, camera: { ...prevScene.camera, roll } };
    }
    store.updateShot(
      shotId,
      { sourceParams: { ...prevSource, pose3d: nextPose } } as any,
      // 倾斜归 3D 姿态栈（PoseEditorCanvas 的 undoStackRef），不进分镜板撤销栈
      { history: 'skip' }
    );
  };

  const handleRollInput = (event: ChangeEvent<HTMLInputElement>) => {
    const roll = clampRoll(Number(event.target.value));
    rollDraggingRef.current = true;
    setRollLocal(roll);
    dispatchRoll(roll, false);
  };

  const handleRollCommit = () => {
    if (!rollDraggingRef.current) return;
    rollDraggingRef.current = false;
    const roll = clampRoll(rollDraftRef.current);
    setRollLocal(roll);
    dispatchRoll(roll, true);
    persistRoll(roll);
  };

  const handleRollReset = () => {
    rollDraggingRef.current = false;
    setRollLocal(ROLL_DEFAULT);
    dispatchRoll(ROLL_DEFAULT, true);
    persistRoll(ROLL_DEFAULT);
  };

  return (
    <div className="border-t-2 border-black dark:border-white pt-3">
      <button
        type="button"
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center justify-between text-sm font-bold uppercase mb-2 hover:bg-gray-100 dark:hover:bg-gray-800 -mx-2 px-2 py-1 rounded"
      >
        {t('pose3d.cameraControls')}
        <span className="text-xs">{expanded ? '▼' : '▶'}</span>
      </button>
      {expanded && (
        <div className="space-y-3">
          <div className="mb-3">
            <label className="block text-xs font-bold uppercase mb-1">{t('pose3d.framing')}</label>
            <div className="flex gap-1 flex-wrap">
              {framingOptions.map((option) => (
                <button
                  key={option}
                  onClick={() => handleFramingChange(option)}
                  className={`pixel-border-button px-2 py-1 text-xs ${
                    shot.framing === option
                      ? 'bg-black text-white dark:bg-white dark:text-black'
                      : 'bg-white dark:bg-gray-700 hover:bg-gray-100 dark:hover:bg-gray-600'
                  }`}
                >
                  {language === 'zh'
                    ? t(`framing.${option}` as any)
                    : `${t(`framing.${option}` as any)} (${option})`}
                </button>
              ))}
            </div>
          </div>
          <div>
            <label className="block text-xs font-bold uppercase mb-1">{t('pose3d.cameraAnglePresets')}</label>
            <div className="flex gap-1 flex-wrap">
              {anglePresets.map((preset, index) => (
                <button
                  key={index}
                  onClick={() => handlePresetSelect(preset)}
                  className={`pixel-border-button px-2 py-1 text-xs ${
                    shot.cameraAngle === preset.angle
                      ? 'bg-black text-white dark:bg-white dark:text-black'
                      : 'bg-white dark:bg-gray-700 hover:bg-gray-100 dark:hover:bg-gray-600'
                  }`}
                >
                  {formatAngleLabel(language, preset.angle, preset.height, t)}
                </button>
              ))}
            </div>
          </div>
          <div>
            <label className="block text-xs font-bold uppercase mb-1">视角</label>
            <div className="flex items-center gap-2">
              <input
                type="range"
                min={FOV_MIN}
                max={FOV_MAX}
                step={FOV_STEP}
                value={fovDraft}
                aria-label="视角"
                data-testid="pose3d-fov-range"
                onChange={handleFovInput}
                onPointerDown={() => { fovDraggingRef.current = true; }}
                onPointerUp={handleFovCommit}
                onMouseUp={handleFovCommit}
                onKeyUp={handleFovCommit}
                onBlur={handleFovCommit}
                className="flex-1 min-w-0 accent-black dark:accent-white"
              />
              <span className="text-xs tabular-nums w-9 text-right shrink-0">{fovDraft}°</span>
            </div>
            <button
              type="button"
              onClick={handleFovReset}
              data-testid="pose3d-fov-reset"
              className="pixel-border-button px-2 py-1 text-xs mt-2"
            >
              复位 50°
            </button>
          </div>
          <div className="mt-3">
            <label className="block text-xs font-bold uppercase mb-1">倾斜</label>
            <div className="flex items-center gap-2">
              <input
                type="range"
                min={ROLL_MIN}
                max={ROLL_MAX}
                step={ROLL_STEP}
                value={rollDraft}
                aria-label="倾斜"
                data-testid="pose3d-roll-range"
                onChange={handleRollInput}
                onPointerDown={() => { rollDraggingRef.current = true; }}
                onPointerUp={handleRollCommit}
                onMouseUp={handleRollCommit}
                onKeyUp={handleRollCommit}
                onBlur={handleRollCommit}
                className="flex-1 min-w-0 accent-black dark:accent-white"
              />
              <span
                className="text-xs tabular-nums w-9 text-right shrink-0"
                data-testid="pose3d-roll-value"
              >
                {rollDraft}°
              </span>
            </div>
            <button
              type="button"
              onClick={handleRollReset}
              data-testid="pose3d-roll-reset"
              className="pixel-border-button px-2 py-1 text-xs mt-2"
            >
              复位 0°
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
