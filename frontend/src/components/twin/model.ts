import { Matrix4, Quaternion, Vector3 } from "three";
import { jointValue, type TwinJoint } from "./types";

export type Triple = [number, number, number];
export type Wxyz = [number, number, number, number];
export interface ModelGeom {
  kind: string;
  mesh?: string;
  pos: Triple;
  quat: Wxyz;
  rgba: [number, number, number, number];
  size?: number[];
}
export interface ModelBody {
  name: string;
  parent: string | null;
  pos: Triple;
  quat: Wxyz;
  joint: { name: string; axis: Triple; range: [number, number] | null } | null;
  geoms: ModelGeom[];
}
export interface TwinModel {
  bodies: ModelBody[];
  meshes: Record<string, string>;
  joint_map: Record<string, { mjcf_joint: string; scale: number; offset: number }>;
}

const MODEL_02_MESHES = {
  "model02-wrist-bracket": "/assets/rig-models/model-02/wrist-bracket.stl",
  "model02-d405-housing": "/assets/rig-models/model-02/d405-housing.stl",
};

export function withD405Mount(model: TwinModel): TwinModel {
  const meshes: ModelGeom[] = [
    { kind: "mesh", mesh: "model02-wrist-bracket", pos: [0, 0, 0], quat: [1, 0, 0, 0], rgba: [0.78, 0.78, 0.76, 1] },
    { kind: "mesh", mesh: "model02-d405-housing", pos: [0, 0, 0], quat: [1, 0, 0, 0], rgba: [0.07, 0.07, 0.08, 1] },
  ];
  return {
    ...model,
    meshes: { ...model.meshes, ...MODEL_02_MESHES },
    // The CAD registration already puts both meshes in gripper coordinates.
    // The camera_mount child has the same frame and rotates with wrist roll.
    bodies: model.bodies.map((body) => body.name === "camera_mount" ? { ...body, geoms: meshes } : body),
  };
}

export function quaternionWxyz(quat: Wxyz): Quaternion {
  return new Quaternion(quat[1], quat[2], quat[3], quat[0]);
}

export function bodyQuaternion(body: ModelBody, model: TwinModel, observation?: Readonly<Record<string, number>>): Quaternion {
  const base = quaternionWxyz(body.quat);
  if (!body.joint) return base;
  const mapping = Object.entries(model.joint_map).find(([, map]) => map.mjcf_joint === body.joint?.name);
  if (!mapping) throw new Error(`Missing joint mapping: ${body.joint.name}`);
  const [name, map] = mapping;
  const value = jointValue(observation, name as TwinJoint);
  const angle = value === null ? 0 : map.scale * value + map.offset;
  return base.multiply(new Quaternion().setFromAxisAngle(new Vector3(...body.joint.axis).normalize(), angle));
}

export function modelFrames(model: TwinModel, observation: Readonly<Record<string, number>>): Map<string, Matrix4> {
  const frames = new Map<string, Matrix4>();
  for (const body of model.bodies) {
    const local = new Matrix4().compose(new Vector3(...body.pos), bodyQuaternion(body, model, observation), new Vector3(1, 1, 1));
    if (body.parent) {
      const parent = frames.get(body.parent);
      if (!parent) throw new Error(`Missing model parent: ${body.parent}`);
      local.premultiply(parent);
    }
    frames.set(body.name, local);
  }
  return frames;
}
