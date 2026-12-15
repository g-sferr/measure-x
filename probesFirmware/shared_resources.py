import threading
import socket
import netifaces
import scapy.all as scapy

BUSY = "BUSY"
READY = "READY"

# MY_PC_IFACE = "Wi-Fi" # This is for test on my PC
# WLAN_IFACE = 'wlan0'
ETHERNET_IFACE = 'eth0'
HAT_IFACE = 'rmnet_mhi0.1'

class SharedState:
    _instance = None

    def __new__(cls, prefer_5g: bool = True):
        if cls._instance is None:
            cls._instance = super(SharedState, cls).__new__(cls)
            cls._instance.lock = threading.Lock()
            cls._instance.probe_state = READY
            cls._instance.coordinator_ip = None
            cls._instance.default_nic_name = None
            cls._instance.probe_ip = None
            cls._instance.probe_mac = None
            cls._instance.probe_ip_for_clock_sync = None
            cls._instance.prefer_5g = prefer_5g
        return cls._instance

    def __init__(self, prefer_5g: bool = True):
        if self.probe_ip is None:
            self.prefer_5g = prefer_5g
            self.get_probe_ip()
            self.get_probe_mac()
            self.get_probe_ip_for_clock_sync()

    def _get_iface_ipv4(self, iface_name: str):
        """Return the first non-loopback IPv4 address for iface_name, or None."""
        if not iface_name or iface_name not in netifaces.interfaces():
            return None
        addrs = netifaces.ifaddresses(iface_name).get(netifaces.AF_INET, [])
        for entry in addrs:
            addr = entry.get('addr')
            if addr and not addr.startswith('127.'):
                return addr
        return None

    def _select_network_interface(self):
        """Select (iface_name, ipv4) respecting prefer_5g, then default gateway, then active LAN/NIC."""
        candidates = []
        if self.prefer_5g:
            candidates.append(HAT_IFACE)

        default_gw = netifaces.gateways().get('default', {})
        if netifaces.AF_INET in default_gw:
            candidates.append(default_gw[netifaces.AF_INET][1])

        candidates.append(ETHERNET_IFACE)
        for iface in netifaces.interfaces():
            if iface == 'lo' or (not self.prefer_5g and iface == HAT_IFACE):
                continue
            candidates.append(iface)

        seen = set()
        for iface in candidates:
            if iface in seen:
                continue
            seen.add(iface)
            ip_addr = self._get_iface_ipv4(iface)
            if ip_addr is not None:
                return iface, ip_addr
        return None, None

    def get_probe_ip(self):
        with self.lock:
            if self.probe_ip is None:
                iface, my_ip = self._select_network_interface()
                if iface is not None and my_ip is not None:
                    self.default_nic_name = iface
                    self.probe_ip = my_ip
                    print(f"SharedState: selected nic -> |{iface}| , my_ip -> |{my_ip}| ")
                else:
                    print("SharedState: no active non-loopback IPv4 interface found")
                    self.default_nic_name = None
                    self.probe_ip = "0.0.0.0"
            return self.probe_ip

    def get_probe_mac(self):
        with self.lock:
            if self.probe_mac is None:
                try:
                    if self.default_nic_name is None:
                        iface, _ = self._select_network_interface()
                        self.default_nic_name = iface
                    if self.default_nic_name is None:
                        raise KeyError("No active network interface")
                    my_mac = netifaces.ifaddresses(self.default_nic_name)[netifaces.AF_LINK][0]['addr']
                    print(f"SharedState: selected nic -> |{self.default_nic_name}| , my_mac -> |{my_mac}| ")
                    self.probe_mac = my_mac
                except (KeyError, IndexError, ValueError) as k:
                    print(f"SharedState: exception in retrieve my mac -> {k}")
                    self.probe_mac = "ff:ff:ff:ff:ff:ff"
            return self.probe_mac

    def get_probe_ip_for_clock_sync(self):
        with self.lock:
            if (self.probe_ip_for_clock_sync is None) or (self.probe_ip_for_clock_sync == "0.0.0.0"):
                eth_ip = self._get_iface_ipv4(ETHERNET_IFACE)
                if eth_ip is not None:
                    self.probe_ip_for_clock_sync = eth_ip
                elif self.probe_ip and self.probe_ip != "0.0.0.0":
                    self.probe_ip_for_clock_sync = self.probe_ip
                else:
                    self.probe_ip_for_clock_sync = "0.0.0.0"
                print(f"SharedState: my ip for clock sync -> |{self.probe_ip_for_clock_sync}|")
            return self.probe_ip_for_clock_sync
        """
        available_interfaces = psutil.net_if_addrs().keys()
        print(f"Netcards: {available_interfaces}")
        if HAT_IFACE in available_interfaces:
            my_ip = netifaces.ifaddresses(HAT_IFACE)[netifaces.AF_INET][0]['addr']
        elif WLAN_IFACE in available_interfaces:
            my_ip = netifaces.ifaddresses(WLAN_IFACE)[netifaces.AF_INET][0]['addr']
        elif ETHERNET_IFACE in available_interfaces:
            my_ip = netifaces.ifaddresses(ETHERNET_IFACE)[netifaces.AF_INET][0]['addr']
        elif MY_PC_IFACE in available_interfaces:
            my_ip = netifaces.ifaddresses(MY_PC_IFACE)[netifaces.AF_INET][0]['addr']
        else:
            my_ip = "DA CORREGGERE"
            raise Exception(f"No network interfaces found! List -> {available_interfaces}")
        """

    def set_probe_as_ready(self) -> bool:
        with self.lock:
            self.probe_state = READY
            print(f"SharedState: state setted to |{READY}|")
            return True

    def set_probe_as_busy(self) -> bool:
        with self.lock:
            if self.probe_state == BUSY:
                print(f"SharedState: the probe is already busy")
                return False
            self.probe_state = BUSY
            print(f"SharedState: state setted to |{BUSY}|")
            return True
        
    def probe_is_ready(self) -> bool:
        with self.lock:
            return (self.probe_state == READY)
        
    
    def set_coordinator_ip(self, coordinator_ip):
        with self.lock:
            if (self.coordinator_ip is None):
                self.coordinator_ip = coordinator_ip
                print(f"SharedState: setted coordinator ip -> {self.coordinator_ip}")

    def get_coordinator_ip(self):
        with self.lock:
            return self.coordinator_ip

    @staticmethod
    def get_instance(prefer_5g: bool = True):
        if SharedState._instance is None:
            SharedState._instance = SharedState(prefer_5g=prefer_5g)
        return SharedState._instance
#shared_state = SharedState() # my singleton shared