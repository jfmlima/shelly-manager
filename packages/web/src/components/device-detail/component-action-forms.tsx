import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

export interface ParameterFormProps {
  parameters: Record<string, unknown>;
  onParametersChange: (parameters: Record<string, unknown>) => void;
}

export function SwitchStateForm({
  parameters,
  onParametersChange,
}: ParameterFormProps) {
  return (
    <div className="space-y-4">
      <div>
        <Label htmlFor="on">Switch State</Label>
        <Select
          value={parameters.on?.toString() || ""}
          onValueChange={(value) =>
            onParametersChange({ ...parameters, on: value === "true" })
          }
        >
          <SelectTrigger>
            <SelectValue placeholder="Select state" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="true">On</SelectItem>
            <SelectItem value="false">Off</SelectItem>
          </SelectContent>
        </Select>
      </div>
    </div>
  );
}

export function PositionForm({
  parameters,
  onParametersChange,
}: ParameterFormProps) {
  return (
    <div className="space-y-4">
      <div>
        <Label htmlFor="position">Position (0-100)</Label>
        <Input
          id="position"
          type="number"
          min="0"
          max="100"
          value={parameters.pos?.toString() || ""}
          onChange={(e) =>
            onParametersChange({
              ...parameters,
              pos: parseInt(e.target.value),
            })
          }
          placeholder="Enter position"
        />
      </div>
    </div>
  );
}

export function UpdateChannelForm({
  parameters,
  onParametersChange,
}: ParameterFormProps) {
  return (
    <div className="space-y-4">
      <div>
        <Label htmlFor="stage">Update Channel</Label>
        <Select
          value={(parameters.stage as string) || "stable"}
          onValueChange={(value) =>
            onParametersChange({ ...parameters, stage: value })
          }
        >
          <SelectTrigger>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="stable">Stable</SelectItem>
            <SelectItem value="beta">Beta</SelectItem>
          </SelectContent>
        </Select>
      </div>
    </div>
  );
}
