export type SourceFieldType = "text" | "integer" | "boolean" | "reference" | "references";
export type SourceExample = string | number | boolean | string[] | null;

export type SourceField = {
  key: string;
  label: string;
  type: SourceFieldType;
  description: string;
  example: SourceExample;
  nullable?: boolean;
};

export type SourceCollection = {
  key: string;
  label: string;
  description: string;
  records: number;
  shape?: "tuple";
  groups: { label: string; fields: SourceField[] }[];
};

export type SourceProfile = {
  name: string;
  description: string;
  metrics: { label: string; value: number }[];
  collections: SourceCollection[];
};
