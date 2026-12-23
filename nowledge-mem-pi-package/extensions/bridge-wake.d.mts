export function subscribe(session: string, wake: () => void, status: (message: string) => void): (() => void) | undefined;
