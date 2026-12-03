PermissionMap = dict[str, bool]
"""Permission name -> whether it is active (True) or denied (False).

Keys are exactly the Role_Permissions of the employee's role; a value is
True when the permission is in the Effective_Permissions and False when a
Deny_Override denies it.
"""
