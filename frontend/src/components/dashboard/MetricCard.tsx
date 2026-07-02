import { Card } from "@/components/ui/card";
import { LucideIcon, TrendingUp, TrendingDown, Minus } from "lucide-react";

interface MetricCardProps {
  title: string;
  value: string;
  change: string;
  icon: LucideIcon;
  trend: "up" | "down" | "neutral";
  iconColor?: "cyan" | "blue" | "purple" | "green";
}

export const MetricCard = ({ 
  title, 
  value, 
  change, 
  icon: Icon, 
  trend,
  iconColor = "cyan"
}: MetricCardProps) => {
  const trendIcon = {
    up: TrendingUp,
    down: TrendingDown,
    neutral: Minus,
  }[trend];
  
  const TrendIcon = trendIcon;
  
  const trendColor = {
    up: "text-emerald-500",
    down: "text-red-500",
    neutral: "text-gray-400",
  }[trend];

  const iconColorClasses = {
    cyan:   "bg-cyan-500/15 text-cyan-400 ring-1 ring-cyan-500/20",
    blue:   "bg-blue-500/15 text-blue-400 ring-1 ring-blue-500/20",
    purple: "bg-violet-500/15 text-violet-400 ring-1 ring-violet-500/20",
    green:  "bg-emerald-500/15 text-emerald-400 ring-1 ring-emerald-500/20",
  }[iconColor];

  const changeColor = {
    up: "text-emerald-400",
    down: "text-red-400",
    neutral: "text-muted-foreground",
  }[trend];

  const accentBorder = {
    cyan:   "border-t-cyan-500/40",
    blue:   "border-t-blue-500/40",
    purple: "border-t-violet-500/40",
    green:  "border-t-emerald-500/40",
  }[iconColor];

  return (
    <Card className={`p-6 rounded-2xl shadow-medium hover:shadow-strong transition-all duration-200 bg-card border border-border border-t-2 ${accentBorder}`}>
      <div className="flex items-start justify-between mb-4">
        <div className={`w-12 h-12 rounded-xl flex items-center justify-center ${iconColorClasses}`}>
          <Icon className="w-6 h-6" />
        </div>
        <TrendIcon className={`w-5 h-5 ${trendColor}`} />
      </div>
      <p className="text-sm font-medium text-muted-foreground mb-2">{title}</p>
      <p className="text-3xl font-bold text-foreground mb-1">{value}</p>
      <p className={`text-sm ${changeColor}`}>{change}</p>
    </Card>
  );
};
