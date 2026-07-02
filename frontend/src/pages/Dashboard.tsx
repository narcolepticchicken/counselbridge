import { useNavigate } from 'react-router-dom';
import { StatsCard } from '@/components/StatsCard';
import { StatusBadge } from '@/components/StatusBadge';
import { SLATimer } from '@/components/SLATimer';
import { ConfidenceBadge } from '@/components/ConfidenceBadge';
import {
  dashboardStats,
  activityFeed,
  reviewItems,
  reviewVolumeData,
  responseTimeData,
} from '@/lib/mockData';
import {
  Inbox,
  CheckCircle2,
  Clock,
  FileText,
  AlertTriangle,
  Activity,
  ArrowRight,
} from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  LineChart,
  Line,
  Legend,
} from 'recharts';
import { formatDistanceToNow } from 'date-fns';

export function Dashboard() {
  const navigate = useNavigate();

  const recentReviews = reviewItems.slice(0, 5);
  const urgentReviews = reviewItems.filter(
    (r) => r.status === 'Pending' || r.status === 'In Review'
  ).slice(0, 3);

  const activityIcon = (type: string) => {
    switch (type) {
      case 'review':
        return <Inbox className="w-4 h-4 text-blue-500" />;
      case 'document':
        return <FileText className="w-4 h-4 text-emerald-500" />;
      case 'audit':
        return <Activity className="w-4 h-4 text-slate-500" />;
      case 'system':
        return <AlertTriangle className="w-4 h-4 text-amber-500" />;
      default:
        return <Activity className="w-4 h-4 text-slate-400" />;
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-slate-800">Dashboard</h1>
        <p className="text-sm text-slate-500 mt-0.5">
          Overview of your legal AI operations
        </p>
      </div>

      {/* Stats Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatsCard
          title="Pending Reviews"
          value={dashboardStats.pendingReviews}
          subtitle="Awaiting attorney review"
          icon={Inbox}
          variant="warning"
          trend={{ value: 12, direction: 'up', label: 'vs last week' }}
          onClick={() => navigate('/review-queue')}
        />
        <StatsCard
          title="Answered Today"
          value={dashboardStats.answeredToday}
          subtitle="Reviews completed today"
          icon={CheckCircle2}
          variant="success"
          trend={{ value: 8, direction: 'up', label: 'vs yesterday' }}
        />
        <StatsCard
          title="Avg Response Time"
          value={`${dashboardStats.avgResponseTime}h`}
          subtitle="Average time to resolution"
          icon={Clock}
          variant="default"
          trend={{ value: 5, direction: 'down', label: 'vs last week' }}
        />
        <StatsCard
          title="Documents"
          value={dashboardStats.totalDocuments}
          subtitle="Total in knowledge base"
          icon={FileText}
          variant="default"
        />
      </div>

      {/* Charts + Activity Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Review Volume Chart */}
        <div className="lg:col-span-2 bg-white rounded-xl border border-border p-5">
          <h3 className="text-sm font-semibold text-slate-800 mb-4">Review Volume (Last 7 Days)</h3>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={reviewVolumeData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="date" tick={{ fontSize: 12 }} stroke="#94a3b8" />
              <YAxis tick={{ fontSize: 12 }} stroke="#94a3b8" />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#fff',
                  border: '1px solid #e2e8f0',
                  borderRadius: '0.5rem',
                  fontSize: '0.75rem',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '0.75rem' }} />
              <Bar dataKey="reviews" fill="#d97706" radius={[4, 4, 0, 0]} name="Received" />
              <Bar dataKey="answered" fill="#059669" radius={[4, 4, 0, 0]} name="Answered" />
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Activity Feed */}
        <div className="bg-white rounded-xl border border-border p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-slate-800">Recent Activity</h3>
            <span className="text-2xs text-muted-foreground">Live</span>
          </div>
          <div className="space-y-3">
            {activityFeed.slice(0, 7).map((item) => (
              <div key={item.id} className="flex items-start gap-2.5">
                <div className="mt-0.5 flex-shrink-0">{activityIcon(item.type)}</div>
                <div className="flex-1 min-w-0">
                  <p className="text-xs text-slate-700 leading-relaxed">{item.message}</p>
                  <p className="text-2xs text-slate-400 mt-0.5">
                    {formatDistanceToNow(new Date(item.timestamp), { addSuffix: true })}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Response Time + SLA Alerts */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Response Time Trend */}
        <div className="lg:col-span-2 bg-white rounded-xl border border-border p-5">
          <h3 className="text-sm font-semibold text-slate-800 mb-4">Average Response Time Trend</h3>
          <ResponsiveContainer width="100%" height={200}>
            <LineChart data={responseTimeData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="date" tick={{ fontSize: 12 }} stroke="#94a3b8" />
              <YAxis tick={{ fontSize: 12 }} stroke="#94a3b8" unit="h" />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#fff',
                  border: '1px solid #e2e8f0',
                  borderRadius: '0.5rem',
                  fontSize: '0.75rem',
                }}
                formatter={(value: number) => [`${value}h`, 'Avg Response']}
              />
              <Line
                type="monotone"
                dataKey="avgTime"
                stroke="#1e293b"
                strokeWidth={2}
                dot={{ fill: '#1e293b', r: 3 }}
                name="Response Time"
              />
            </LineChart>
          </ResponsiveContainer>
        </div>

        {/* SLA Alerts */}
        <div className="bg-white rounded-xl border border-border p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-slate-800">SLA Alerts</h3>
            <span className="bg-red-100 text-red-700 text-2xs font-bold px-2 py-0.5 rounded-full">
              {urgentReviews.length} urgent
            </span>
          </div>
          <div className="space-y-3">
            {urgentReviews.map((review) => (
              <div
                key={review.id}
                onClick={() => navigate(`/review/${review.id}`)}
                className="p-3 rounded-lg border border-slate-100 hover:border-slate-200 hover:bg-slate-50 transition-colors cursor-pointer"
              >
                <div className="flex items-center justify-between mb-1.5">
                  <span className="text-2xs font-semibold text-slate-500">{review.id.toUpperCase()}</span>
                  <StatusBadge status={review.status} size="sm" />
                </div>
                <p className="text-xs text-slate-700 line-clamp-2 mb-2">{review.question}</p>
                <SLATimer deadline={review.slaDeadline} size="sm" />
              </div>
            ))}
          </div>
          <button
            onClick={() => navigate('/review-queue')}
            className="mt-3 w-full text-center text-xs text-accent hover:text-accent/80 font-medium flex items-center justify-center gap-1"
          >
            View all reviews
            <ArrowRight className="w-3 h-3" />
          </button>
        </div>
      </div>

      {/* Recent Reviews Table */}
      <div className="bg-white rounded-xl border border-border p-5">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold text-slate-800">Recent Reviews</h3>
          <button
            onClick={() => navigate('/review-queue')}
            className="text-xs text-accent hover:text-accent/80 font-medium flex items-center gap-1"
          >
            View all
            <ArrowRight className="w-3 h-3" />
          </button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left text-2xs font-semibold text-slate-500 uppercase tracking-wider py-2 pr-4">ID</th>
                <th className="text-left text-2xs font-semibold text-slate-500 uppercase tracking-wider py-2 pr-4">Question</th>
                <th className="text-left text-2xs font-semibold text-slate-500 uppercase tracking-wider py-2 pr-4">Status</th>
                <th className="text-left text-2xs font-semibold text-slate-500 uppercase tracking-wider py-2 pr-4">Confidence</th>
                <th className="text-left text-2xs font-semibold text-slate-500 uppercase tracking-wider py-2">SLA</th>
              </tr>
            </thead>
            <tbody>
              {recentReviews.map((review) => (
                <tr
                  key={review.id}
                  onClick={() => navigate(`/review/${review.id}`)}
                  className="border-b border-border/50 hover:bg-slate-50 transition-colors cursor-pointer"
                >
                  <td className="py-2.5 pr-4 text-xs font-medium text-slate-700">{review.id.toUpperCase()}</td>
                  <td className="py-2.5 pr-4 text-xs text-slate-600 max-w-xs truncate">{review.question}</td>
                  <td className="py-2.5 pr-4">
                    <StatusBadge status={review.status} size="sm" />
                  </td>
                  <td className="py-2.5 pr-4">
                    <ConfidenceBadge confidence={review.confidence} size="sm" />
                  </td>
                  <td className="py-2.5">
                    <SLATimer deadline={review.slaDeadline} size="sm" />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
