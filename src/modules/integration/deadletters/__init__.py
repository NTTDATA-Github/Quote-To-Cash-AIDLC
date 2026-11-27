"""Dead letters: Service Bus messages that exhausted their delivery retries.

A dead letter lives in Service Bus itself (each subscription's own built-in
`$DeadLetterQueue`) — this module doesn't store the messages; it reads them on demand,
groups them by likely root cause, and lets an operator resend (redeliver to the topic) or
purge (discard) one or many. What *is* stored here is the audit trail of what was actually
resent or purged, by whom, and under what verdict — Service Bus itself keeps no record of
that once a message leaves the dead-letter queue.
"""
