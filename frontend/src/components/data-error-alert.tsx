import { OctagonAlert, RefreshCw } from 'lucide-react';
import { Alert, AlertAction, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { DataLoadError } from '@/data/loaders';

interface DataErrorAlertProps {
  error: DataLoadError;
  onRetry?: () => void;
}

export function DataErrorAlert({ error, onRetry }: DataErrorAlertProps) {
  return (
    <Alert
      variant="destructive"
      className="border-status-bad/40 bg-status-bad-bg text-foreground"
      data-testid="data-error-alert"
    >
      <OctagonAlert className="text-status-bad" />
      <AlertTitle className="flex flex-wrap items-center gap-2 text-sm font-semibold">
        <span>Data validation error</span>
        <Badge
          variant="outline"
          className="border-status-bad/50 font-mono text-[11px] text-status-bad"
        >
          {error.fileName}
        </Badge>
      </AlertTitle>
      <AlertDescription className="mt-1 space-y-2 text-foreground/90">
        <p className="font-mono text-xs break-words">{error.details}</p>
        <p className="text-xs text-muted-foreground">
          Regenerate the static bundle with <code>make frontend-data</code> and reload.
        </p>
      </AlertDescription>
      {onRetry ? (
        <AlertAction>
          <Button variant="outline" size="xs" onClick={onRetry}>
            <RefreshCw className="size-3" />
            Retry
          </Button>
        </AlertAction>
      ) : null}
    </Alert>
  );
}
