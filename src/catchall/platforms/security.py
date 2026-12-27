"""Windows access control for local state and IPC."""
import pywintypes
import win32api
import win32file
import win32security as security


def user_sid():
    token = security.OpenProcessToken(win32api.GetCurrentProcess(), security.TOKEN_QUERY)
    return security.GetTokenInformation(token, security.TokenUser)[0]


def attributes(*, directory=False):
    sid = security.ConvertSidToStringSid(user_sid())
    flags = "OICI" if directory else ""
    descriptor = security.ConvertStringSecurityDescriptorToSecurityDescriptor(
        f"O:{sid}D:P(A;{flags};FA;;;{sid})", security.SDDL_REVISION_1)
    attrs = pywintypes.SECURITY_ATTRIBUTES()
    attrs.SECURITY_DESCRIPTOR = descriptor
    return attrs


def secure_directory(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        win32file.CreateDirectory(str(path), attributes(directory=True))
    except pywintypes.error as error:
        if error.winerror != 183:
            raise PermissionError from error
    # Never rewrite permissions on a user-supplied directory.
    descriptor = security.GetFileSecurity(
        str(path), security.OWNER_SECURITY_INFORMATION | security.DACL_SECURITY_INFORMATION)
    sid = user_sid()
    acl = descriptor.GetSecurityDescriptorDacl()
    if descriptor.GetSecurityDescriptorOwner() != sid or acl is None:
        raise PermissionError
    allowed = {security.ConvertSidToStringSid(sid), "S-1-5-18", "S-1-5-32-544"}
    for index in range(acl.GetAceCount()):
        header, *_, trustee = acl.GetAce(index)
        if header[0] != security.ACCESS_DENIED_ACE_TYPE and security.ConvertSidToStringSid(trustee) not in allowed:
            raise PermissionError("请指定当前用户专用的新目录。")
