export type JSONValue =
  | string
  | number
  | boolean
  | null
  | JSONValue[]
  | { [key: string]: JSONValue };

export type ComponentType =
  // Layout
  | "container"
  | "row"
  | "column"
  | "grid"
  | "card"
  | "section"
  | "form"
  // Input
  | "input"
  | "textarea"
  | "select"
  | "checkbox"
  | "radio_group"
  | "date_picker"
  | "slider"
  // Actions
  | "button"
  | "icon_button"
  | "dropdown_menu"
  // Display
  | "text"
  | "heading"
  | "badge"
  | "image"
  | "avatar"
  | "divider"
  | "alert"
  | "list"
  | "list_item"
  | "code_block"
  | "algorithm_viz"
  | "math_plot"
  | "equation_solver"
  | "flow_graph"
  | "simulation_runner"
  | "interactive_simulator"
  | "simulation_artifact"
  // Data visualization
  | "table"
  | "bar_chart"
  | "line_chart"
  | "progress"
  | "stat_card"
  | "statistics_card"
  // 3D Web Graphics
  | "scene_3d"
  | "object_3d"
  | "model_3d"
  | "text_3d"
  | "background_3d"
  | "particles_3d"
  | "environment_3d"
  | "light_3d"
  | "camera_3d"
  | "group_3d"
  | "three_scene"
  | "three_object"
  | "three_model"
  | "three_text"
  | "three_background"
  | "three_particles"
  | "three_environment"
  | "three_lighting"
  | "three_camera"
  | "three_group";

export type Geometry3DShape = "box" | "sphere" | "cylinder" | "cone" | "torus" | "plane";

export type Animation3DTrigger =
  | "on_load"
  | "on_hover"
  | "on_click"
  | "on_scroll"
  | "on_state_change";

export interface Transform3D {
  position?: [number, number, number];
  rotation?: [number, number, number];
  scale?: [number, number, number];
}

export interface Material3DConfig {
  color?: string;
  metalness?: number;
  roughness?: number;
  opacity?: number;
  wireframe?: boolean;
}

export interface Animation3DConfig {
  property: "rotation" | "position" | "scale" | "color";
  trigger: Animation3DTrigger;
  axis?: "x" | "y" | "z";
  speed?: number;
  duration?: number;
  delay?: number;
  easing?: "linear" | "easeInOut";
  repeat?: boolean;
  autoplay?: boolean;
  targetColor?: string;
}

export type StateValueType = "string" | "number" | "boolean" | "array" | "object";

export interface ComponentDefinition {
  id: string;
  name: string;
  type: ComponentType | string;
  properties: Record<string, JSONValue>;
}

export interface LayoutNode {
  component_id: string;
  parent_id: string;
  direction?: "row" | "column";
}

export interface StateField {
  path: string;
  value_type: StateValueType;
  initial_value: JSONValue;
  required?: boolean;
}

export interface StateDefinition {
  fields: StateField[];
}

export interface ActionDefinition {
  id: string;
  event: "click" | "submit" | "input" | "change" | "toggle";
  component_id: string;
  operation:
    | "set_state"
    | "append_item"
    | "remove_item"
    | "toggle_state"
    | "navigate"
    | "show"
    | "hide";
  state_path: string | null;
  value?: JSONValue;
  target_component_id?: string | null;
}

export interface AppSpec {
  schema_version?: string;
  title?: string;
  description?: string;
  components: string[];
  component_definitions: ComponentDefinition[];
  layout: LayoutNode[];
  state: StateDefinition;
  actions: ActionDefinition[];
}

export interface MutationSnapshot {
  app_id: string;
  version: number;
  app_spec: AppSpec;
}
