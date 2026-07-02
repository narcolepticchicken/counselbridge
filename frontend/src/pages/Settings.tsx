import { useState } from 'react';
import { routingRules, escalationPolicies, integrations } from '@/lib/mockData';
import { StatusBadge } from '@/components/StatusBadge';
import {
  Settings as SettingsIcon,
  Route,
  ShieldAlert,
  Plug,
  Lock,
  Plus,
  Pencil,
  Trash2,
  ToggleLeft,
  ToggleRight,
  Slack,
  Globe,
  Mail,
  Server,
} from 'lucide-react';

type SettingsTab = 'general' | 'routing' | 'escalation' | 'integrations' | 'security';

export function SettingsPage() {
  const [activeTab, setActiveTab] = useState<SettingsTab>('general');
  const [rules, setRules] = useState(routingRules);
  const [policies, setPolicies] = useState(escalationPolicies);

  const toggleRule = (id: string) => {
    setRules(rules.map((r) => (r.id === id ? { ...r, enabled: !r.enabled } : r)));
  };

  const togglePolicy = (id: string) => {
    setPolicies(policies.map((p) => (p.id === id ? { ...p, enabled: !p.enabled } : p)));
  };

  const tabs: { id: SettingsTab; label: string; icon: typeof SettingsIcon }[] = [
    { id: 'general', label: 'General', icon: SettingsIcon },
    { id: 'routing', label: 'Routing Rules', icon: Route },
    { id: 'escalation', label: 'Escalation Policies', icon: ShieldAlert },
    { id: 'integrations', label: 'Integrations', icon: Plug },
    { id: 'security', label: 'Security', icon: Lock },
  ];

  const integrationIcon = (type: string) => {
    switch (type) {
      case 'Slack': return <Slack className="w-5 h-5" />;
      case 'Web Chat': return <Globe className="w-5 h-5" />;
      case 'Email': return <Mail className="w-5 h-5" />;
      case 'API': return <Server className="w-5 h-5" />;
      default: return <Plug className="w-5 h-5" />;
    }
  };

  return (
    <div className="space-y-4">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-slate-800">Settings</h1>
        <p className="text-sm text-slate-500 mt-0.5">Configure platform policies and integrations</p>
      </div>

      {/* Tabs */}
      <div className="flex border-b border-border overflow-x-auto">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`flex items-center gap-2 px-4 py-3 text-sm font-medium border-b-2 transition-colors whitespace-nowrap ${
              activeTab === tab.id
                ? 'border-slate-800 text-slate-800'
                : 'border-transparent text-slate-500 hover:text-slate-700'
            }`}
          >
            <tab.icon className="w-4 h-4" />
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      <div className="min-h-[400px]">
        {/* General */}
        {activeTab === 'general' && (
          <div className="max-w-2xl space-y-6">
            <div className="bg-white rounded-xl border border-border p-5">
              <h3 className="text-sm font-semibold text-slate-800 mb-4">Organization Settings</h3>
              <div className="space-y-4">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Organization Name</label>
                  <input
                    defaultValue="CounselBridge Legal"
                    className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Default SLA (hours)</label>
                  <input
                    type="number"
                    defaultValue={24}
                    className="w-32 px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Auto-escalation threshold</label>
                  <input
                    type="number"
                    defaultValue={80}
                    className="w-32 px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30"
                  />
                  <p className="text-2xs text-slate-400 mt-1">Percentage of SLA elapsed before escalation</p>
                </div>
                <div className="flex items-center gap-3">
                  <input type="checkbox" defaultChecked className="rounded border-slate-300 text-primary focus:ring-accent" />
                  <span className="text-sm text-slate-700">Enable real-time notifications</span>
                </div>
                <div className="flex items-center gap-3">
                  <input type="checkbox" defaultChecked className="rounded border-slate-300 text-primary focus:ring-accent" />
                  <span className="text-sm text-slate-700">Require attorney approval for all AI responses</span>
                </div>
              </div>
              <div className="mt-5 flex justify-end">
                <button className="px-4 py-2 text-xs font-medium bg-slate-800 text-white rounded-lg hover:bg-slate-700 transition-colors">
                  Save Changes
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Routing Rules */}
        {activeTab === 'routing' && (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <p className="text-sm text-slate-500">{rules.length} routing rules defined</p>
              <button className="flex items-center gap-1.5 px-3 py-2 text-xs font-medium bg-slate-800 text-white rounded-lg hover:bg-slate-700 transition-colors">
                <Plus className="w-3.5 h-3.5" />
                Add Rule
              </button>
            </div>
            <div className="space-y-3">
              {rules.map((rule) => (
                <div key={rule.id} className="bg-white rounded-xl border border-border p-4">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <span className="text-xs font-mono text-slate-400">#{rule.priority}</span>
                      <h4 className="text-sm font-semibold text-slate-800">{rule.name}</h4>
                      <StatusBadge status={rule.enabled ? 'Active' : 'Inactive'} size="sm" />
                    </div>
                    <div className="flex items-center gap-1">
                      <button onClick={() => toggleRule(rule.id)} className="p-1.5 hover:bg-slate-100 rounded transition-colors">
                        {rule.enabled ? (
                          <ToggleRight className="w-5 h-5 text-emerald-500" />
                        ) : (
                          <ToggleLeft className="w-5 h-5 text-slate-400" />
                        )}
                      </button>
                      <button className="p-1.5 hover:bg-slate-100 rounded transition-colors">
                        <Pencil className="w-3.5 h-3.5 text-slate-400" />
                      </button>
                      <button className="p-1.5 hover:bg-red-50 rounded transition-colors">
                        <Trash2 className="w-3.5 h-3.5 text-red-400" />
                      </button>
                    </div>
                  </div>
                  <div className="mt-3 flex items-center gap-2 text-xs">
                    <span className="px-2 py-0.5 bg-slate-100 text-slate-600 rounded">IF</span>
                    <span className="text-slate-700">{rule.condition.field} {rule.condition.operator} &ldquo;{String(rule.condition.value)}&rdquo;</span>
                    <span className="px-2 py-0.5 bg-accent/10 text-accent rounded">THEN</span>
                    <span className="text-slate-700">{rule.action}{rule.target ? ` → ${rule.target}` : ''}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Escalation Policies */}
        {activeTab === 'escalation' && (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <p className="text-sm text-slate-500">{policies.length} escalation policies</p>
              <button className="flex items-center gap-1.5 px-3 py-2 text-xs font-medium bg-slate-800 text-white rounded-lg hover:bg-slate-700 transition-colors">
                <Plus className="w-3.5 h-3.5" />
                Add Policy
              </button>
            </div>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {policies.map((policy) => (
                <div key={policy.id} className="bg-white rounded-xl border border-border p-4">
                  <div className="flex items-center justify-between mb-3">
                    <div className="flex items-center gap-2">
                      <ShieldAlert className="w-4 h-4 text-amber-500" />
                      <h4 className="text-sm font-semibold text-slate-800">{policy.name}</h4>
                    </div>
                    <button onClick={() => togglePolicy(policy.id)} className="p-1 hover:bg-slate-100 rounded">
                      {policy.enabled ? (
                        <ToggleRight className="w-4 h-4 text-emerald-500" />
                      ) : (
                        <ToggleLeft className="w-4 h-4 text-slate-400" />
                      )}
                    </button>
                  </div>
                  <div className="space-y-2 text-xs">
                    <div className="flex justify-between">
                      <span className="text-slate-500">Trigger</span>
                      <span className="text-slate-700 font-medium">{policy.trigger}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-500">SLA</span>
                      <span className="text-slate-700 font-medium">{policy.slaMinutes >= 60 ? `${Math.floor(policy.slaMinutes / 60)}h` : `${policy.slaMinutes}m`}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-500">Notify</span>
                      <span className="text-slate-700">{policy.notifyUsers.length} users</span>
                    </div>
                    <div>
                      <span className="text-slate-500">Conditions:</span>
                      <ul className="mt-1 space-y-0.5">
                        {policy.conditions.map((c, i) => (
                          <li key={i} className="text-slate-600 flex items-center gap-1.5">
                            <span className="w-1 h-1 rounded-full bg-slate-300" />
                            {c}
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Integrations */}
        {activeTab === 'integrations' && (
          <div className="space-y-4">
            <p className="text-sm text-slate-500">{integrations.length} connected integrations</p>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {integrations.map((integ) => (
                <div key={integ.id} className="bg-white rounded-xl border border-border p-5">
                  <div className="flex items-center justify-between mb-4">
                    <div className="flex items-center gap-3">
                      <div className={`w-10 h-10 rounded-lg flex items-center justify-center ${
                        integ.status === 'Connected' ? 'bg-emerald-50' :
                        integ.status === 'Error' ? 'bg-red-50' : 'bg-slate-50'
                      }`}>
                        {integrationIcon(integ.type)}
                      </div>
                      <div>
                        <h4 className="text-sm font-semibold text-slate-800">{integ.name}</h4>
                        <p className="text-2xs text-slate-400">{integ.type}</p>
                      </div>
                    </div>
                    <StatusBadge status={integ.status} size="sm" />
                  </div>
                  <div className="space-y-1.5">
                    {Object.entries(integ.config).map(([key, value]) => (
                      <div key={key} className="flex justify-between text-xs">
                        <span className="text-slate-500 capitalize">{key}</span>
                        <span className="text-slate-700 font-medium">{value}</span>
                      </div>
                    ))}
                    {integ.lastSync && (
                      <div className="flex justify-between text-xs pt-2 border-t border-border mt-2">
                        <span className="text-slate-500">Last sync</span>
                        <span className="text-slate-700">{integ.lastSync}</span>
                      </div>
                    )}
                  </div>
                  <div className="flex gap-2 mt-4">
                    <button className="flex-1 px-3 py-1.5 text-2xs font-medium bg-slate-100 text-slate-600 rounded-lg hover:bg-slate-200 transition-colors">
                      Configure
                    </button>
                    {integ.status !== 'Connected' && (
                      <button className="flex-1 px-3 py-1.5 text-2xs font-medium bg-emerald-50 text-emerald-700 rounded-lg hover:bg-emerald-100 transition-colors">
                        Reconnect
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Security */}
        {activeTab === 'security' && (
          <div className="max-w-2xl space-y-6">
            <div className="bg-white rounded-xl border border-border p-5">
              <h3 className="text-sm font-semibold text-slate-800 mb-4 flex items-center gap-2">
                <Lock className="w-4 h-4 text-slate-500" />
                Security Settings
              </h3>
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-slate-700">Two-Factor Authentication</p>
                    <p className="text-2xs text-slate-400">Require 2FA for all users</p>
                  </div>
                  <ToggleRight className="w-5 h-5 text-emerald-500" />
                </div>
                <div className="border-t border-border pt-4 flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-slate-700">Session Timeout</p>
                    <p className="text-2xs text-slate-400">Auto-logout after inactivity</p>
                  </div>
                  <select className="px-3 py-1.5 text-xs border border-slate-200 rounded-lg bg-white">
                    <option>15 minutes</option>
                    <option>30 minutes</option>
                    <option>1 hour</option>
                    <option>4 hours</option>
                  </select>
                </div>
                <div className="border-t border-border pt-4 flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-slate-700">Audit Log Retention</p>
                    <p className="text-2xs text-slate-400">Keep audit events for</p>
                  </div>
                  <select className="px-3 py-1.5 text-xs border border-slate-200 rounded-lg bg-white">
                    <option>30 days</option>
                    <option>90 days</option>
                    <option>1 year</option>
                    <option>7 years</option>
                  </select>
                </div>
                <div className="border-t border-border pt-4 flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-slate-700">Data Encryption</p>
                    <p className="text-2xs text-slate-400">AES-256 encryption at rest</p>
                  </div>
                  <span className="text-xs font-medium text-emerald-600 bg-emerald-50 px-2 py-0.5 rounded-full">Active</span>
                </div>
                <div className="border-t border-border pt-4 flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-slate-700">IP Allowlist</p>
                    <p className="text-2xs text-slate-400">Restrict access by IP address</p>
                  </div>
                  <ToggleLeft className="w-5 h-5 text-slate-400" />
                </div>
              </div>
            </div>

            <div className="bg-white rounded-xl border border-border p-5">
              <h3 className="text-sm font-semibold text-slate-800 mb-4">API Keys</h3>
              <div className="flex items-center justify-between p-3 bg-slate-50 rounded-lg">
                <div>
                  <p className="text-xs font-medium text-slate-700">Production API Key</p>
                  <p className="text-2xs text-slate-400 font-mono mt-0.5">cb_live_••••••••••••••••</p>
                </div>
                <button className="px-3 py-1.5 text-2xs font-medium text-slate-600 bg-white border border-slate-200 rounded hover:bg-slate-50 transition-colors">
                  Regenerate
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
