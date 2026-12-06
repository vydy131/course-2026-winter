export type Role = 'VOTER' | 'ORGANIZER' | 'ADMIN';

export interface User {
  id: string;
  email: string;
  display_name: string;
  role: Role;
  is_active: boolean;
}

export interface Option {
  id: string;
  label: string;
  position: number;
}

export interface Election {
  id: string;
  title: string;
  description: string | null;
  status: 'DRAFT' | 'SCHEDULED' | 'ACTIVE' | 'CLOSED' | 'PUBLISHED' | 'CANCELLED';
  opens_at: string;
  closes_at: string;
  config_hash: string | null;
  head_hash: string | null;
  ballot_count: number;
  options: Option[];
  participation_status?: 'ELIGIBLE' | 'VOTED' | null;
}

export interface Receipt {
  payload: {
    ballot_hash: string;
    ballot_id: string;
    config_hash: string;
    election_id: string;
    format: string;
    key_id: string;
    sequence: number;
    version: number;
  };
  signature: string;
}

export interface Results {
  ballot_count: number;
  counts: { option_id: string; votes: number }[];
  leaders: string[];
}
