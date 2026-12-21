#!/usr/bin/env python3

# a simple arm linker with following features:
# 1. support to compress section including realloc
# 2. use external compressor and toolchain
# 3. link both object file and raw binary

# author: https://github.com/laqieer

from contextlib import contextmanager
import fcntl
import glob
import getopt
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile


MIN_CACHE_ENTRIES = 16
MAX_CACHE_RECORDS = 16


def rreplace(self, old, new, *max):
    count = len(self)
    if max and str(max[0]).isdigit():
        count = max[0]
    return new.join(self.rsplit(old, count))


def _ensure_private_temp_subdir(prefix, create=True):
    uid = os.getuid() if hasattr(os, 'getuid') else 0
    path = os.path.join(tempfile.gettempdir(), '%s-%d' % (prefix, uid))
    try:
        created_here = False
        if not os.path.lexists(path):
            if not create:
                return None
            try:
                os.mkdir(path, 0o700)
                created_here = True
            except FileExistsError:
                created_here = False
        if created_here:
            os.chmod(path, 0o700)
        st = os.lstat(path)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            return None
        if hasattr(os, 'getuid') and st.st_uid != uid:
            return None
        if (st.st_mode & 0o077) != 0 or stat.S_IMODE(st.st_mode) != 0o700:
            return None
    except OSError:
        return None
    return path


def _read_verified_private_file(path, expected_sha256=None):
    uid = os.getuid() if hasattr(os, 'getuid') else None
    flags = (
        os.O_RDONLY
        | getattr(os, 'O_NOFOLLOW', 0)
        | getattr(os, 'O_NONBLOCK', 0)
    )
    fd = -1
    try:
        fd = os.open(path, flags)
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return None
        if uid is not None and st.st_uid != uid:
            return None
        if (st.st_mode & 0o077) != 0:
            return None
        if hasattr(os, 'set_blocking'):
            os.set_blocking(fd, True)
        max_bytes = 128 * 1024 * 1024
        if st.st_size > max_bytes:
            return None
        digest = hashlib.sha256()
        chunks = []
        total = 0
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                return None
            digest.update(chunk)
            chunks.append(chunk)
        hex_digest = digest.hexdigest()
        if expected_sha256 is not None and hex_digest != expected_sha256:
            return None
        return (b''.join(chunks), hex_digest)
    except OSError:
        return None
    finally:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass


def output_lock_path(outputfile):
    output = os.path.abspath(outputfile)
    digest = hashlib.sha256(output.encode('utf-8')).hexdigest()
    uid = os.getuid() if hasattr(os, 'getuid') else 0
    lock_dir = os.path.join(
        tempfile.gettempdir(), 'fe8-arm-linker-locks-%d' % uid)
    os.makedirs(lock_dir, mode=0o700, exist_ok=True)
    return os.path.join(lock_dir, digest + '.lock')


def _hash_regular_file_nonblocking(path):
    flags = (
        os.O_RDONLY
        | getattr(os, 'O_NOFOLLOW', 0)
        | getattr(os, 'O_NONBLOCK', 0)
    )
    fd = -1
    try:
        fd = os.open(path, flags)
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return None
        if hasattr(os, 'set_blocking'):
            os.set_blocking(fd, True)
        digest = hashlib.sha256()
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            digest.update(chunk)
        return (st.st_size, st.st_mtime_ns, digest.hexdigest())
    except OSError:
        return None
    finally:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass


def _sha256_regular_file(path):
    hashed = _hash_regular_file_nonblocking(path)
    return hashed[2] if hashed is not None else None


def _tool_identity(token):
    if not token:
        return ['']
    candidate = token
    if os.sep not in token and (not os.altsep or os.altsep not in token):
        resolved = shutil.which(token)
        if not resolved:
            return None
        candidate = resolved
    try:
        real = os.path.realpath(candidate)
    except OSError:
        return None
    hashed = _hash_regular_file_nonblocking(real)
    if hashed is None:
        return None
    return [real, hashed[0], hashed[1], hashed[2]]


def compute_packing_cache_key(obj_list, base_addr, ld, objcopy, compressor):
    if len(obj_list) < MIN_CACHE_ENTRIES:
        return None
    self_sha = _sha256_regular_file(os.path.abspath(__file__))
    ld_id = _tool_identity(ld)
    objcopy_id = _tool_identity(objcopy)
    compressor_id = _tool_identity(compressor) if compressor else ['']
    if self_sha is None or ld_id is None or objcopy_id is None or compressor_id is None:
        return None
    uses_lz = False
    entries = []
    for filename, section, comptype in obj_list:
        file_sha = _sha256_regular_file(filename)
        if file_sha is None:
            return None
        if comptype == 'lz':
            uses_lz = True
        label_key = (
            os.path.basename(filename)
            if (is_binary(filename) or comptype is not None)
            else ''
        )
        entries.append((label_key, section, comptype or '', file_sha))
    gbagfx_id = ['']
    if uses_lz and compressor:
        gbagfx_id = _tool_identity('tools/gbagfx/gbagfx')
        if gbagfx_id is None:
            return None
    payload = {
        'schema': 2,
        'linker_script_sha256': self_sha,
        'base_addr': base_addr,
        'ld': ld_id,
        'objcopy': objcopy_id,
        'compressor': compressor_id,
        'gbagfx': gbagfx_id,
        'entries': entries,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def _try_restore_or_touch_cached_output(cache_key, outputfile):
    if not cache_key:
        return False
    cache_dir = _ensure_private_temp_subdir('fe8-arm-linker-cache', create=False)
    if cache_dir is None:
        return False
    meta_path = os.path.join(cache_dir, cache_key + '.json')
    cached_obj = os.path.join(cache_dir, cache_key + '.o')
    cached_sym = os.path.join(cache_dir, cache_key + '.sym.o')
    meta_loaded = _read_verified_private_file(meta_path)
    if meta_loaded is None:
        return False
    try:
        meta = json.loads(meta_loaded[0].decode('utf-8'))
    except (UnicodeError, ValueError, RecursionError):
        return False
    if not isinstance(meta, dict) or meta.get('cache_key') != cache_key:
        return False
    expected_obj_sha = meta.get('output_sha256')
    expected_sym_sha = meta.get('sym_sha256')
    if not expected_obj_sha or not expected_sym_sha:
        return False

    output = os.fspath(outputfile)
    output_sym = output + '.sym.o'
    previous, previous_sym = previous_output_paths(output)
    if (
        not os.path.lexists(previous)
        and not os.path.lexists(previous_sym)
        and _sha256_regular_file(output) == expected_obj_sha
        and _sha256_regular_file(output_sym) == expected_sym_sha
    ):
        try:
            os.utime(output, None)
            os.utime(output_sym, None)
        except OSError:
            return False
        try:
            os.utime(meta_path, None)
        except OSError:
            pass
        return True

    obj_verified = _read_verified_private_file(cached_obj, expected_obj_sha)
    if obj_verified is None:
        return False
    sym_verified = _read_verified_private_file(cached_sym, expected_sym_sha)
    if sym_verified is None:
        return False
    obj_bytes = obj_verified[0]
    sym_bytes = sym_verified[0]

    def copy_from_cache(staging):
        with open(staging, 'wb') as out_obj:
            out_obj.write(obj_bytes)
        with open(staging + '.sym.o', 'wb') as out_sym:
            out_sym.write(sym_bytes)

    try:
        build_and_publish_output(output, copy_from_cache)
    except OSError:
        return False
    try:
        os.utime(meta_path, None)
    except OSError:
        pass
    return True


def _store_cached_output(cache_key, outputfile):
    if not cache_key:
        return
    cache_dir = _ensure_private_temp_subdir('fe8-arm-linker-cache', create=True)
    if cache_dir is None:
        return
    output = os.fspath(outputfile)
    output_sym = output + '.sym.o'
    obj_sha = _sha256_regular_file(output)
    sym_sha = _sha256_regular_file(output_sym)
    if obj_sha is None or sym_sha is None:
        return
    tmp_paths = []
    try:
        with tempfile.NamedTemporaryFile(
            dir=cache_dir, prefix='.' + cache_key + '.', suffix='.o.tmp', delete=False
        ) as handle_obj:
            tmp_obj = handle_obj.name
            tmp_paths.append(tmp_obj)
            os.fchmod(handle_obj.fileno(), 0o600)
            with open(output, 'rb') as src_obj:
                shutil.copyfileobj(src_obj, handle_obj)
        with tempfile.NamedTemporaryFile(
            dir=cache_dir, prefix='.' + cache_key + '.', suffix='.sym.o.tmp', delete=False
        ) as handle_sym:
            tmp_sym = handle_sym.name
            tmp_paths.append(tmp_sym)
            os.fchmod(handle_sym.fileno(), 0o600)
            with open(output_sym, 'rb') as src_sym:
                shutil.copyfileobj(src_sym, handle_sym)
        with tempfile.NamedTemporaryFile(
            mode='w',
            encoding='utf-8',
            dir=cache_dir,
            prefix='.' + cache_key + '.',
            suffix='.json.tmp',
            delete=False,
        ) as handle_meta:
            tmp_meta = handle_meta.name
            tmp_paths.append(tmp_meta)
            os.fchmod(handle_meta.fileno(), 0o600)
            json.dump(
                {
                    'cache_key': cache_key,
                    'output_sha256': obj_sha,
                    'sym_sha256': sym_sha,
                },
                handle_meta,
                sort_keys=True,
            )
        for final_path in (
            os.path.join(cache_dir, cache_key + '.o'),
            os.path.join(cache_dir, cache_key + '.sym.o'),
            os.path.join(cache_dir, cache_key + '.json'),
        ):
            if os.path.lexists(final_path):
                st_dest = os.lstat(final_path)
                if stat.S_ISLNK(st_dest.st_mode) or not stat.S_ISREG(st_dest.st_mode):
                    raise OSError('non-regular destination in cache')
        os.replace(tmp_obj, os.path.join(cache_dir, cache_key + '.o'))
        os.replace(tmp_sym, os.path.join(cache_dir, cache_key + '.sym.o'))
        os.replace(tmp_meta, os.path.join(cache_dir, cache_key + '.json'))
        # Keep the private temp cache bounded.
        def _lstat_mtime_ns(candidate):
            try:
                return os.lstat(candidate).st_mtime_ns
            except OSError:
                return 0

        metas = sorted(
            glob.glob(os.path.join(cache_dir, '*.json')),
            key=_lstat_mtime_ns,
            reverse=True,
        )
        for old_meta in metas[MAX_CACHE_RECORDS:]:
            stem = old_meta[:-5]
            for suffix in ('.json', '.o', '.sym.o'):
                try:
                    os.unlink(stem + suffix)
                except OSError:
                    pass
    except (OSError, UnicodeError, ValueError, TypeError):
        for tmp in tmp_paths:
            try:
                if os.path.lexists(tmp):
                    os.unlink(tmp)
            except OSError:
                pass


@contextmanager
def output_lock(outputfile, is_debug=False):
    lock_path = output_lock_path(outputfile)
    with open(lock_path, 'a+', encoding='utf-8') as lock_file:
        if is_debug:
            print('Waiting for output lock: %s' % lock_path, flush=True)
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            if is_debug:
                print('Acquired output lock: %s' % lock_path, flush=True)
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def staging_output_path(outputfile):
    output = os.path.abspath(outputfile)
    output_dir = os.path.dirname(output)
    if not os.path.isdir(output_dir):
        os.makedirs(output_dir, exist_ok=True)
    prefix = '.%s.' % os.path.basename(output)
    descriptor, staging = tempfile.mkstemp(
        prefix=prefix, suffix='.tmp', dir=output_dir)
    os.close(descriptor)
    os.unlink(staging)
    return staging


def stale_staging_output_paths(outputfile):
    output = os.path.abspath(outputfile)
    output_dir = os.path.dirname(output)
    prefix = '.%s.' % os.path.basename(output)
    return glob.glob(os.path.join(output_dir, prefix + '*.tmp*'))


def remove_staging_outputs(staging):
    for filename in glob.glob(staging + '*'):
        if os.path.isfile(filename):
            os.unlink(filename)


def previous_output_paths(outputfile):
    output = os.fspath(outputfile)
    return output + '.previous', output + '.sym.o.previous'


def recover_incomplete_publish(outputfile):
    output = os.fspath(outputfile)
    output_sym = output + '.sym.o'
    previous, previous_sym = previous_output_paths(output)
    has_output = os.path.isfile(output)
    has_output_sym = os.path.isfile(output_sym)
    has_previous = os.path.isfile(previous)
    has_previous_sym = os.path.isfile(previous_sym)

    if not has_previous and not has_previous_sym:
        return

    if has_previous and has_previous_sym:
        if has_output and has_output_sym:
            os.unlink(previous)
            os.unlink(previous_sym)
            return
        if has_output:
            os.unlink(output)
        if has_output_sym:
            os.unlink(output_sym)
        os.replace(previous, output)
        os.replace(previous_sym, output_sym)
        return

    if has_previous:
        if has_output:
            os.unlink(output)
        os.replace(previous, output)
    else:
        if has_output_sym:
            os.unlink(output_sym)
        os.replace(previous_sym, output_sym)


def build_and_publish_output(outputfile, builder):
    output = os.fspath(outputfile)
    for filename in stale_staging_output_paths(output):
        if os.path.isfile(filename):
            os.unlink(filename)
    recover_incomplete_publish(output)
    staging = staging_output_path(output)
    staging_sym = staging + '.sym.o'
    previous, previous_sym = previous_output_paths(output)
    moved_output = False
    moved_sym = False
    published_output = False
    published_sym = False
    try:
        builder(staging)

        if not os.path.isfile(staging):
            raise RuntimeError('linker did not produce staged output: %s' % staging)
        if not os.path.isfile(staging_sym):
            raise RuntimeError(
                'linker did not produce staged symbol output: %s' % staging_sym)

        if os.path.isfile(output):
            os.replace(output, previous)
            moved_output = True
        if os.path.isfile(output + '.sym.o'):
            os.replace(output + '.sym.o', previous_sym)
            moved_sym = True

        os.replace(staging, output)
        published_output = True
        os.replace(staging_sym, output + '.sym.o')
        published_sym = True
    except BaseException:
        if published_output and os.path.isfile(output):
            os.unlink(output)
        if published_sym and os.path.isfile(output + '.sym.o'):
            os.unlink(output + '.sym.o')
        if moved_output:
            os.replace(previous, output)
        if moved_sym:
            os.replace(previous_sym, output + '.sym.o')
        raise
    finally:
        remove_staging_outputs(staging)
        for filename in (previous, previous_sym):
            if os.path.isfile(filename):
                os.unlink(filename)


def run_with_output_lock(outputfile, command, is_debug=False):
    with output_lock(outputfile, is_debug):
        return command()


def run_locked_command(outputfile, command, is_debug=False):
    def run():
        if is_debug:
            print('Running with output lock: %s' % ' '.join(command))
        return subprocess.call(command)

    return run_with_output_lock(outputfile, run, is_debug)


def parse_linker_script(filename):
    obj_list = []
    with open(filename, 'r') as f:
        text = f.readlines()
    for line in text:
        if line[0] not in ('#', '\n'):
            if ">" in line:
                obj_sec, comp = line.split(">")
                obj_sec = obj_sec.strip()
                comp = comp.strip()
            else:
                obj_sec = line.strip()
                comp = None
            if "|" in obj_sec:
                obj, sec = obj_sec.split("|")
                obj = obj.strip()
                sec = sec.strip()
            else:
                obj = obj_sec
                sec = '.data'
            obj_list.append((obj, sec, comp))
    return obj_list

def convert_binary_to_object(filename, objcopy, with_label, is_debug):
    if with_label:
        label = os.path.basename(filename).split(".")
        # omit extension name .4bpp
        if label[1] == '4bpp':
            label = label[0]
        else:
            label = label[0] + '_' + label[1]
        cmd = '%s -I binary -O elf32-littlearm -B armv4t -S --add-symbol %s=.data:0 %s %s.o' \
            % (objcopy, label, filename, filename)
    else:
        cmd = '%s -I binary -O elf32-littlearm -B armv4t -S %s %s.o' \
            % (objcopy, filename, filename)
    if is_debug:
        print(cmd)
    os.system(cmd)
    return filename + '.o'

def is_binary(filename):
    return os.path.splitext(filename)[-1] not in ('.o', '.obj', '.elf')

def compress_binary(filename, comptype, compressor, is_debug):
    cmd = '%s %s %s' % (compressor, filename, comptype)
    if is_debug:
        print(cmd)
    os.system(cmd)
    return filename + '.' + comptype

def link_first_object(outputfile, filename, base_addr, ld, is_debug):
    cmd = '%s -e 0x%X -Tdata 0x%X -o %s %s' % (
        ld, base_addr, base_addr,outputfile, filename)
    if is_debug:
        print(cmd)
    os.system(cmd)

def link_to_output(outputfile, filename, section, base_addr, ld,
                   is_merge, is_debug):
    if is_merge:
        unique_section = ''
        symbol_file = ' -R %s.sym.o' % outputfile
    else:
        unique_section = ' --unique=%s' % section
        symbol_file = ' -R %s.sym.o' % rreplace(outputfile, '.bak.o', '', 1)
    cmd = 'cp %s %s.bak.o' % (outputfile, outputfile)
    if is_debug:
        print(cmd)
    os.system(cmd)
    cmd = '%s --no-warn-mismatch -e 0x%X -Tdata 0x%X%s%s -o %s %s.bak.o %s' % (
        ld, base_addr, base_addr, unique_section, symbol_file, outputfile,
        outputfile, filename)
    if is_debug:
        print(cmd)
    os.system(cmd)

def extract_symbol_file(filename, objcopy, is_debug):
    cmd = '%s --extract-symbol %s %s.sym.o' \
            % (objcopy, filename, filename)
    if is_debug:
        print(cmd)
    os.system(cmd)

def change_outputfile_type(outputfile, objcopy, is_debug):
    cmd = 'mv %s %s' % (convert_binary_to_object(
        dump_binary_from_object(outputfile, '', objcopy, is_debug),
        objcopy, False, is_debug), outputfile)
    if is_debug:
        print(cmd)
    os.system(cmd)

def dump_binary_from_object(filename, section, objcopy, is_debug):
    index = filename.rfind(".")
    if section == '':
        bin_name = filename[:index] + '.bin'
        cmd = '%s -O binary %s %s' % (objcopy, filename, bin_name)
    else:
        n_sec = section
        if n_sec[0] != '.':
            n_sec = '.' + section
        if n_sec[-1] != '.':
            n_sec = section + '.'
        bin_name = filename[:index] + n_sec + 'bin'
        cmd = '%s -O binary -j %s %s %s' % (objcopy, section, filename, bin_name)
    if is_debug:
        print(cmd)
    os.system(cmd)
    return bin_name

def remove_section_in_object(filename, section, objcopy, is_debug):
    cmd = 'cp %s %s.bak.o' % (filename, filename)
    if is_debug:
        print(cmd)
    os.system(cmd)
    cmd = '%s -O elf32-littlearm -B armv4t -R %s %s.bak.o %s' % (
        objcopy, section, filename, filename)
    if is_debug:
        print(cmd)
    os.system(cmd)

def process_first_object(filename, section, objcopy, comptype, compressor,
                         is_debug):
    if is_binary(filename):
        if comptype is not None:
            filename = compress_binary(filename, comptype, compressor, is_debug)
        filename = convert_binary_to_object(filename, objcopy, True, is_debug)
    else:
        if comptype is not None:
            filename = dump_binary_from_object(filename, section, objcopy,
                                               is_debug)
            filename = compress_binary(filename, comptype, compressor, is_debug)
            filename = convert_binary_to_object(filename, objcopy, True, is_debug)
    return filename

def process_input_object(filename, outputfile, section, base_addr, ld, objcopy,
                         comptype, compressor, is_debug):
    if is_binary(filename):
        if comptype is not None:
            filename = compress_binary(filename, comptype, compressor, is_debug)
        filename = convert_binary_to_object(filename, objcopy, True, is_debug)
    else:
        if comptype is not None:
            cmd = 'cp %s %s.bak.o' % (outputfile, outputfile)
            if is_debug:
                print(cmd)
            os.system(cmd)
            link_to_output(outputfile + '.bak.o', filename, section, base_addr,
                           ld, False, is_debug)
            filename_2 = dump_binary_from_object(outputfile + '.bak.o',
                                                 section, objcopy, is_debug)
#            cmd = 'mv %s.bak.o %s' % (outputfile, outputfile)
#            if is_debug:
#                print(cmd)
#            os.system(cmd)
#            remove_section_in_object(outputfile, section, objcopy, is_debug)
            filename = filename + '.bin'
            cmd = 'cp %s %s' % (filename_2, filename)
            if is_debug:
                print(cmd)
            os.system(cmd)
            filename = compress_binary(filename, comptype, compressor, is_debug)
            filename = convert_binary_to_object(filename, objcopy, True, is_debug)
    return filename

def link_objects(obj_list, outputfile, base_addr,
                 ld, objcopy, compressor, is_debug):
#    os.mkdir('link_temp')
#    os.chdir('link_temp')
    # handle the first object
    total_number = len(obj_list)
    filename = obj_list[0][0]
    comptype = obj_list[0][2]
    section = obj_list[0][1]
    print('Compressing linking (1/%d): %s' % (total_number, filename))
    filename = process_first_object(filename, section, objcopy,
                                    comptype, compressor, is_debug)
    link_first_object(outputfile, filename, base_addr, ld, is_debug)
    extract_symbol_file(outputfile, objcopy, is_debug)
    change_outputfile_type(outputfile, objcopy, is_debug)
    # link other objects
    for i, obj in enumerate(obj_list[1:]):
        print('Compressing linking (%d/%d): %s'
              % (i + 2, total_number, filename))
        filename = obj[0]
        comptype = obj[2]
        section = obj[1]
        filename = process_input_object(filename, outputfile, section,
                                        base_addr, ld, objcopy,
                                        comptype, compressor, is_debug)
        link_to_output(outputfile, filename, section, base_addr, ld, True,
                       is_debug)
        extract_symbol_file(outputfile, objcopy, is_debug)
        change_outputfile_type(outputfile, objcopy, is_debug)
#    cmd = 'cp %s ../%s' % (outputfile, outputfile)
#    if is_debug:
#        print(cmd)
#    os.system(cmd)
#    os.chdir('../')
#    os.rmdir('link_temp')

def main(argv):
    outputfile = 'out.o'
    ld = 'arm-none-eabi-ld'
    objcopy = ''
    compressor = ''
    linker_script = 'linker_script.txt'
    base_addr = 0
    is_debug = False
    is_dependency = False
    lock_output = None
    try:
        opts, args = getopt.getopt(argv, "ho:l:c:t:b:dm",
                                   ["help", "output=", "script=", "base=",
                                    "ld=", "objcopy=", "compressor=", "debug",
                                    "dependency", "lock-output="])
    except getopt.GetoptError:
        print('Error: wrong option. Use -h for help information.')
        sys.exit(1)
    for opt, arg in opts:
        if opt in ('-h', '--help'):
            print('options:\n')
            print('\t-h, --help\tPrint a summary of the command-line options \
on the standard output and exit.\n')
            print('\t-o, --output <file>\tSet the output file. \
Default: out.o\n')
            print('\t-t, --script <file>\tSet the linker script. \
Default: linker_script.txt.\n')
            print('\t-b, --base <address>\tSet the base address (Hexadecimal) \
. Default: 0.')
            print('\t-l, --ld <program>\tSet the ld. \
Default: arm-none-eabi-ld.\n')
            print('\t--objcopy <program>\tSet the objcopy. \
Default: arm-none-eabi-objcopy. \
Defaul to use objcopy in the same toolchain if ld is set with -l or --ld.\n')
            print('\t-c, --compressor <program>\tSet the compressor. \
Default: compressor.py.\n')
            print('\t-d, --debug\tEnable debug infomation output.\n')
            print('\t-m, --dependency\tOutput dependency from linker script \
for makefile.\n')
            print('\t--lock-output <file>\tRun the remaining command while \
holding this output lock.\n')
            sys.exit()
        elif opt in ('-o', '--output'):
            outputfile = arg
        elif opt in ('-t', '--script'):
            linker_script = arg
        elif opt in ('-l', '--ld'):
            ld = arg
        elif opt == '--objcopy':
            objcopy = arg
        elif opt in ('-c', '--compressor'):
            compressor = arg
        elif opt in ('-b', '--base'):
            base_addr = int(arg, 16)
        elif opt in ('-d', '--debug'):
            is_debug = True
        elif opt in ('-m', '--dependency'):
            is_dependency = True
        elif opt == '--lock-output':
            lock_output = arg
    if lock_output is not None:
        if not args:
            print('Error: --lock-output requires a command after --.', file=sys.stderr)
            return 2
        return run_locked_command(lock_output, args, is_debug)
    obj_list = parse_linker_script(linker_script)
    if is_dependency:
        s = []
        for obj in obj_list:
            s.append(obj[0])
        print(" ".join(s))
        sys.exit()
    if objcopy == '':
        objcopy = rreplace(ld, 'ld', 'objcopy', 1)
    with output_lock(outputfile, is_debug):
        cache_key = compute_packing_cache_key(
            obj_list, base_addr, ld, objcopy, compressor)
        if _try_restore_or_touch_cached_output(cache_key, outputfile):
            if is_debug:
                print('Reused content-verified packed output: %s' % outputfile,
                      flush=True)
            return

        def build(staging):
            link_objects(obj_list, staging, base_addr, ld, objcopy, compressor,
                         is_debug)

        build_and_publish_output(outputfile, build)
        _store_cached_output(cache_key, outputfile)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        argv = ['-h']
    else:
        argv = sys.argv[1:]
    status = main(argv)
    if status is not None:
        sys.exit(status)
