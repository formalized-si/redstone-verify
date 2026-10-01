// NOT written with a divider: provable, and the certificate path must handle $div
module notdiv(input a, output y);
  wire [3:0] x = {3'b0, a} + 4'd1;
  wire [3:0] q = 4'd9 / x;
  assign y = q[0];
endmodule
