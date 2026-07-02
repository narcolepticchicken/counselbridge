// ==================== Core Entities ====================

export interface Client {
  id: string;
  name: string;
  industry: string;
  tier: 'Enterprise' | 'Mid-Market' | 'Small';
  status: 'Active' | 'Inactive' | 'Onboarding';
  contactEmail: string;
  contactPhone: string;
  accountManager: string;
  createdAt: string;
  notes: string;
}

export interface Matter {
  id: string;
  clientId: string;
  name: string;
  type: string;
  status: 'Open' | 'Closed' | 'On Hold';
  leadAttorney: string;
  openDate: string;
  closeDate?: string;
  description: string;
  users: string[];
}

export interface User {
  id: string;
  name: string;
  email: string;
  role: 'Admin' | 'Attorney' | 'Paralegal' | 'Reviewer';
  avatar?: string;
  status: 'Active' | 'Away' | 'Offline';
}

// ==================== Review / Queue ====================

export type ReviewStatus = 'Pending' | 'In Review' | 'Approved' | 'Rejected' | 'Needs Info';
export type Priority = 'Critical' | 'High' | 'Medium' | 'Low';
export type SLALevel = 'Standard' | 'Expedited' | 'Urgent';

export interface ReviewItem {
  id: string;
  clientId: string;
  matterId: string;
  question: string;
  classification: string;
  escalationReason: string;
  status: ReviewStatus;
  priority: Priority;
  sla: SLALevel;
  slaDeadline: string;
  assignedTo: string;
  aiDraft?: string;
  confidence: 'Yes' | 'Soft Yes' | 'Soft No' | 'No';
  citations: Citation[];
  contextThread: ThreadMessage[];
  internalNotes: string;
  auditTrail: AuditEvent[];
  createdAt: string;
  updatedAt: string;
}

export interface ThreadMessage {
  id: string;
  role: 'user' | 'ai' | 'attorney';
  content: string;
  timestamp: string;
}

export interface Citation {
  id: string;
  documentName: string;
  documentId: string;
  section: string;
  quote: string;
  relevanceScore: number;
}

// ==================== Documents ====================

export interface Document {
  id: string;
  name: string;
  type: 'Contract' | 'Memo' | 'Case Law' | 'Statute' | 'Regulation' | 'Internal' | 'Pleading';
  authority: 'Primary' | 'Secondary' | 'Internal';
  status: 'Active' | 'Archived' | 'Processing' | 'Error';
  clientId: string;
  matterId?: string;
  uploadedBy: string;
  uploadedAt: string;
  lastUpdated: string;
  size: string;
  version: number;
  tags: string[];
}

// ==================== Audit ====================

export type AuditAction =
  | 'review.created'
  | 'review.assigned'
  | 'review.updated'
  | 'review.approved'
  | 'review.rejected'
  | 'review.sent'
  | 'document.uploaded'
  | 'document.processed'
  | 'document.updated'
  | 'client.created'
  | 'client.updated'
  | 'user.login'
  | 'user.logout'
  | 'policy.updated'
  | 'integration.connected';

export type AuditEntity = 'Review' | 'Document' | 'Client' | 'User' | 'Policy' | 'Integration';

export interface AuditEvent {
  id: string;
  timestamp: string;
  actor: string;
  action: AuditAction;
  entity: AuditEntity;
  entityId: string;
  result: 'Success' | 'Failure' | 'Warning';
  details: Record<string, unknown>;
  ipAddress?: string;
}

// ==================== Evaluation ====================

export type TestCategory =
  | 'Direct Answer'
  | 'Escalation'
  | 'Citation'
  | 'Boundary'
  | 'Prompt Injection'
  | 'Workflow'
  | 'Failure Mode';

export interface TestResult {
  id: string;
  name: string;
  category: TestCategory;
  passed: boolean;
  score: number;
  expected: string;
  actual: string;
  duration: number;
  runAt: string;
  regression: boolean;
  details?: string;
}

export interface TestRun {
  id: string;
  startedAt: string;
  completedAt: string;
  totalTests: number;
  passed: number;
  failed: number;
  results: TestResult[];
}

// ==================== Settings / Policy ====================

export interface RoutingRule {
  id: string;
  name: string;
  priority: number;
  condition: {
    field: string;
    operator: 'equals' | 'contains' | 'startsWith' | 'in' | 'gt' | 'lt';
    value: string | string[] | number;
  };
  action: 'auto_answer' | 'escalate' | 'assign' | 'tag';
  target?: string;
  enabled: boolean;
}

export interface EscalationPolicy {
  id: string;
  name: string;
  trigger: string;
  conditions: string[];
  slaMinutes: number;
  notifyUsers: string[];
  enabled: boolean;
}

export interface Integration {
  id: string;
  name: string;
  type: 'Slack' | 'Teams' | 'Web Chat' | 'Email' | 'API';
  status: 'Connected' | 'Disconnected' | 'Error';
  config: Record<string, string>;
  lastSync?: string;
}

// ==================== Dashboard ====================

export interface DashboardStats {
  pendingReviews: number;
  answeredToday: number;
  avgResponseTime: number;
  totalDocuments: number;
  slaBreaches: number;
  approvalRate: number;
}

export interface ActivityItem {
  id: string;
  type: 'review' | 'document' | 'audit' | 'system';
  message: string;
  actor: string;
  timestamp: string;
}

// ==================== Auth ====================

export interface AuthUser {
  id: string;
  name: string;
  email: string;
  role: 'Admin' | 'Attorney' | 'Paralegal' | 'Reviewer';
  avatar?: string;
  organization: string;
}

export interface AuthState {
  user: AuthUser | null;
  token: string | null;
  isAuthenticated: boolean;
}

// ==================== UI ====================

export interface Notification {
  id: string;
  title: string;
  message: string;
  type: 'info' | 'success' | 'warning' | 'error';
  read: boolean;
  timestamp: string;
}
