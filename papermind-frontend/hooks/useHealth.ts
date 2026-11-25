import { useQuery } from "@tanstack/react-query";
import api from "@/services/api";

interface HealthResponse {
    status: string;
    service: string;
}

/**
 * Polls the existing backend `/health` endpoint. A modest 30s interval
 * keeps the header status fresh without aggressive polling.
 */
export function useHealth() {
    return useQuery({
        queryKey: ["health"],
        queryFn: async () => {
            const response =
                await api.get<HealthResponse>("/health");
            return response.data;
        },
        staleTime: 15_000,
        refetchInterval: 30_000,
    });
}